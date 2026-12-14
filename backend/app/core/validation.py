"""CSV column mapping, flexible parsing, and strict row-level validation rules.

Guarantees Non-Negotiable Rule 2:
  rows_read == accepted_count + flagged_count + rejected_count
Every row gets a single mutually-exclusive disposition ('accepted', 'flagged', or 'rejected')
along with all detected issue codes and human-readable reasons.
"""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

CANONICAL_SCHEMAS: Dict[str, Dict[str, List[str]]] = {
    "sales": {
        "required": ["date", "product_id", "quantity", "selling_price", "sales_value"],
        "optional": ["transaction_id"],
    },
    "inventory": {
        "required": ["product_id", "current_stock", "reorder_level", "unit_cost", "lead_time_days"],
        "optional": ["on_order_qty", "mrp", "expiry_date"],
    },
    "products": {
        "required": ["product_id", "product_name", "category"],
        "optional": ["pack_size", "shelf_life_days", "launch_date"],
    },
}

COLUMN_SYNONYMS: Dict[str, Dict[str, List[str]]] = {
    "sales": {
        "date": ["date", "txn_date", "sale_date", "sales_date", "order_date", "bill_date", "invoice_date"],
        "product_id": ["product_id", "sku", "sku_code", "sku_id", "item_id", "item_code", "prod_id"],
        "quantity": ["quantity", "qty", "units", "units_sold", "sold_qty", "qty_sold"],
        "selling_price": ["selling_price", "price", "unit_price", "mrp", "rate", "sp"],
        "sales_value": ["sales_value", "total_amt", "total_amount", "amount", "revenue", "line_total", "net_amount", "total"],
        "transaction_id": ["transaction_id", "txn_id", "receipt_no", "invoice_no", "bill_no", "order_id", "voucher_no"],
    },
    "inventory": {
        "product_id": ["product_id", "sku", "sku_code", "sku_id", "item_id", "item_code", "prod_id"],
        "current_stock": ["current_stock", "stock", "on_hand", "qty_on_hand", "stock_qty", "available_stock", "closing_stock"],
        "reorder_level": ["reorder_level", "min_stock", "rol", "reorder_point", "safety_level"],
        "unit_cost": ["unit_cost", "cost", "purchase_price", "cost_price", "buying_price", "cp", "landing_cost"],
        "lead_time_days": ["lead_time_days", "lead_time", "lt_days", "delivery_days", "supplier_days"],
        "on_order_qty": ["on_order_qty", "on_order", "open_po_qty", "in_transit", "pending_order"],
        "mrp": ["mrp", "max_retail_price", "label_price", "printed_price"],
        "expiry_date": ["expiry_date", "exp_date", "best_before", "use_by"],
    },
    "products": {
        "product_id": ["product_id", "sku", "sku_code", "sku_id", "item_id", "item_code", "prod_id"],
        "product_name": ["product_name", "name", "item_name", "title", "sku_name", "description"],
        "category": ["category", "dept", "department", "product_category", "group_name"],
        "pack_size": ["pack_size", "case_pack", "pack_qty", "moq_multiple", "unit_pack"],
        "shelf_life_days": ["shelf_life_days", "shelf_life", "expiry_days"],
        "launch_date": ["launch_date", "created_date", "start_date", "listed_date"],
    },
}

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%Y/%m/%d",
    "%d-%B-%Y",
    "%m/%d/%Y",
)


@dataclass
class RowIssueRecord:
    row_number: int
    disposition: str  # 'accepted' | 'flagged' | 'rejected'
    issue_codes: List[str]
    reason: str
    raw_row: Dict[str, Any]


@dataclass
class FileValidationResult:
    file_type: str
    filename: str
    status: str  # 'loaded' | 'blocked'
    block_reason: Optional[str]
    column_mapping: Dict[str, str]  # canonical_col -> csv_header
    rows_read: int = 0
    accepted_count: int = 0
    flagged_count: int = 0
    rejected_count: int = 0
    raw_sales_value: float = 0.0
    loaded_sales_value: float = 0.0
    rejected_sales_value: float = 0.0
    qty_times_price_value: float = 0.0
    parsed_rows: List[Dict[str, Any]] = field(default_factory=list)
    issues: List[RowIssueRecord] = field(default_factory=list)


def _norm_col(name: str) -> str:
    return re.sub(r"[\s\-]+", "_", name.strip().lower())


def decode_csv_text(raw_bytes: bytes) -> str:
    """Decode CSV bytes safely (supporting UTF-8 BOM and Latin-1 fallback)."""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def read_csv_headers_and_rows(raw_bytes: bytes) -> Tuple[List[str], List[Dict[str, str]]]:
    """Parse CSV text into raw headers and string-preserving row dicts."""
    text = decode_csv_text(raw_bytes).strip()
    if not text:
        return [], []

    reader = csv.reader(io.StringIO(text))
    raw_rows = list(reader)
    if not raw_rows:
        return [], []

    headers = [h.strip() for h in raw_rows[0]]
    # Remove empty trailing columns caused by trailing commas
    while headers and headers[-1] == "":
        headers.pop()
    if not headers:
        return [], []

    dict_rows: List[Dict[str, str]] = []
    for row_vals in raw_rows[1:]:
        # Skip completely blank lines
        if not any(cell.strip() for cell in row_vals):
            continue
        row_dict: Dict[str, str] = {}
        for idx, header in enumerate(headers):
            val = row_vals[idx].strip() if idx < len(row_vals) else ""
            row_dict[header] = val
        dict_rows.append(row_dict)

    return headers, dict_rows


def suggest_column_mapping(file_type: str, headers: Sequence[str]) -> Dict[str, Optional[str]]:
    """Suggest canonical -> CSV header mapping using synonym matching."""
    norm_to_header: Dict[str, str] = {}
    for h in headers:
        nh = _norm_col(h)
        if nh not in norm_to_header:
            norm_to_header[nh] = h

    schema = CANONICAL_SCHEMAS[file_type]
    all_canonical = schema["required"] + schema["optional"]
    synonyms = COLUMN_SYNONYMS[file_type]

    mapping: Dict[str, Optional[str]] = {}
    used_headers: Set[str] = set()
    for canon in all_canonical:
        matched: Optional[str] = None
        for syn in synonyms.get(canon, [canon]):
            candidate = norm_to_header.get(_norm_col(syn))
            if candidate and candidate not in used_headers:
                matched = candidate
                used_headers.add(candidate)
                break
        mapping[canon] = matched
    return mapping


def parse_flexible_date(raw_val: str) -> Optional[date]:
    """Parse ISO and common Indian/US date formats strictly without guessing garbage."""
    s = (raw_val or "").strip()
    if not s:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_number(raw_val: str) -> Optional[float]:
    """Parse numeric string with currency/comma stripping; return None if invalid or blank."""
    s = (raw_val or "").strip()
    if not s:
        return None
    cleaned = s.replace("₹", "").replace("Rs.", "").replace("Rs", "").replace(",", "").strip()
    if cleaned.lower() in {"na", "n/a", "null", "none", "nan", "inf", "-inf", "-"}:
        return None
    try:
        val = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None
    return val


def _resolve_mapping(
    file_type: str,
    headers: Sequence[str],
    user_mapping: Optional[Dict[str, Optional[str]]],
) -> Tuple[Dict[str, str], List[str]]:
    """Combine user mapping with auto-suggestion and return missing required canonical columns."""
    suggested = suggest_column_mapping(file_type, headers)
    header_set = set(headers)
    resolved: Dict[str, str] = {}

    schema = CANONICAL_SCHEMAS[file_type]
    for canon in schema["required"] + schema["optional"]:
        chosen: Optional[str] = None
        if user_mapping and canon in user_mapping:
            candidate = user_mapping[canon]
            if candidate and candidate in header_set:
                chosen = candidate
        elif suggested.get(canon) in header_set:
            chosen = suggested[canon]
        if chosen:
            resolved[canon] = chosen

    missing_required = [c for c in schema["required"] if c not in resolved]
    return resolved, missing_required


def validate_products_csv(
    raw_bytes: bytes,
    filename: str,
    user_mapping: Optional[Dict[str, Optional[str]]] = None,
) -> FileValidationResult:
    """Validate products.csv with strict row accounting."""
    headers, rows = read_csv_headers_and_rows(raw_bytes)
    if not headers or not rows:
        return FileValidationResult(
            file_type="products",
            filename=filename,
            status="blocked",
            block_reason="File is empty or contains no data rows.",
            column_mapping={},
        )

    mapping, missing = _resolve_mapping("products", headers, user_mapping)
    if missing:
        return FileValidationResult(
            file_type="products",
            filename=filename,
            status="blocked",
            block_reason=f"Missing required column(s): {', '.join(missing)}",
            column_mapping=mapping,
        )

    res = FileValidationResult(
        file_type="products",
        filename=filename,
        status="loaded",
        block_reason=None,
        column_mapping=mapping,
    )
    seen_ids: Set[str] = set()

    for idx, raw in enumerate(rows, start=1):
        res.rows_read += 1
        pid = raw.get(mapping["product_id"], "").strip()
        pname = raw.get(mapping["product_name"], "").strip()
        category = raw.get(mapping["category"], "").strip()

        if not pid or not pname or not category:
            missing_fields = [
                lbl
                for lbl, val in [("product_id", pid), ("product_name", pname), ("category", category)]
                if not val
            ]
            reason = f"Missing required value(s): {', '.join(missing_fields)}"
            res.rejected_count += 1
            res.issues.append(
                RowIssueRecord(idx, "rejected", ["missing_required_field"], reason, raw)
            )
            continue

        issue_codes: List[str] = []
        reasons: List[str] = []

        if pid in seen_ids:
            issue_codes.append("duplicate_product_id")
            reasons.append(f"Duplicate product_id '{pid}'; kept first occurrence")
            res.flagged_count += 1
            res.issues.append(
                RowIssueRecord(idx, "flagged", issue_codes, "; ".join(reasons), raw)
            )
            continue
        seen_ids.add(pid)

        pack_size = 1
        if "pack_size" in mapping and raw.get(mapping["pack_size"], "") != "":
            ps_num = parse_number(raw.get(mapping["pack_size"], ""))
            if ps_num is None or ps_num <= 0:
                issue_codes.append("invalid_pack_size_defaulted_1")
                reasons.append("Invalid pack_size; defaulted to 1")
            else:
                pack_size = max(1, int(round(ps_num)))

        shelf_life_days: Optional[int] = None
        if "shelf_life_days" in mapping and raw.get(mapping["shelf_life_days"], "") != "":
            sl_num = parse_number(raw.get(mapping["shelf_life_days"], ""))
            if sl_num is None or sl_num <= 0:
                issue_codes.append("invalid_shelf_life_ignored")
                reasons.append("Invalid shelf_life_days ignored")
            else:
                shelf_life_days = int(round(sl_num))

        launch_date_str: Optional[str] = None
        if "launch_date" in mapping and raw.get(mapping["launch_date"], "") != "":
            ld = parse_flexible_date(raw.get(mapping["launch_date"], ""))
            if ld is None:
                issue_codes.append("invalid_launch_date_ignored")
                reasons.append("Unreadable launch_date ignored")
            else:
                launch_date_str = ld.isoformat()

        disposition = "flagged" if issue_codes else "accepted"
        if disposition == "flagged":
            res.flagged_count += 1
            res.issues.append(
                RowIssueRecord(idx, "flagged", issue_codes, "; ".join(reasons), raw)
            )
        else:
            res.accepted_count += 1

        res.parsed_rows.append(
            {
                "product_id": pid,
                "product_name": pname,
                "category": category,
                "pack_size": pack_size,
                "shelf_life_days": shelf_life_days,
                "launch_date": launch_date_str,
            }
        )

    return res


def validate_inventory_csv(
    raw_bytes: bytes,
    filename: str,
    user_mapping: Optional[Dict[str, Optional[str]]] = None,
) -> FileValidationResult:
    """Validate inventory.csv with strict row accounting and incomplete-data flags."""
    headers, rows = read_csv_headers_and_rows(raw_bytes)
    if not headers or not rows:
        return FileValidationResult(
            file_type="inventory",
            filename=filename,
            status="blocked",
            block_reason="File is empty or contains no data rows.",
            column_mapping={},
        )

    mapping, missing = _resolve_mapping("inventory", headers, user_mapping)
    if missing:
        return FileValidationResult(
            file_type="inventory",
            filename=filename,
            status="blocked",
            block_reason=f"Missing required column(s): {', '.join(missing)}",
            column_mapping=mapping,
        )

    res = FileValidationResult(
        file_type="inventory",
        filename=filename,
        status="loaded",
        block_reason=None,
        column_mapping=mapping,
    )
    seen_ids: Set[str] = set()

    for idx, raw in enumerate(rows, start=1):
        res.rows_read += 1
        pid = raw.get(mapping["product_id"], "").strip()
        if not pid:
            res.rejected_count += 1
            res.issues.append(
                RowIssueRecord(idx, "rejected", ["missing_product_id"], "Missing product_id", raw)
            )
            continue

        raw_stock = raw.get(mapping["current_stock"], "").strip()
        raw_rol = raw.get(mapping["reorder_level"], "").strip()
        raw_cost = raw.get(mapping["unit_cost"], "").strip()
        raw_lt = raw.get(mapping["lead_time_days"], "").strip()
        raw_oo = raw.get(mapping["on_order_qty"], "").strip() if "on_order_qty" in mapping else ""
        raw_mrp = raw.get(mapping["mrp"], "").strip() if "mrp" in mapping else ""
        raw_exp = raw.get(mapping["expiry_date"], "").strip() if "expiry_date" in mapping else ""

        # Check fatal unreadable numerics
        unit_cost = parse_number(raw_cost)
        if unit_cost is None or unit_cost < 0:
            res.rejected_count += 1
            res.issues.append(
                RowIssueRecord(
                    idx,
                    "rejected",
                    ["unreadable_unit_cost"],
                    f"Unreadable or invalid unit_cost '{raw_cost}'",
                    raw,
                )
            )
            continue

        if raw_stock != "" and parse_number(raw_stock) is None:
            res.rejected_count += 1
            res.issues.append(
                RowIssueRecord(
                    idx,
                    "rejected",
                    ["unreadable_stock"],
                    f"Unreadable current_stock '{raw_stock}'",
                    raw,
                )
            )
            continue

        if raw_rol != "" and parse_number(raw_rol) is None:
            res.rejected_count += 1
            res.issues.append(
                RowIssueRecord(
                    idx,
                    "rejected",
                    ["unreadable_reorder_level"],
                    f"Unreadable reorder_level '{raw_rol}'",
                    raw,
                )
            )
            continue

        if raw_lt != "" and parse_number(raw_lt) is None:
            res.rejected_count += 1
            res.issues.append(
                RowIssueRecord(
                    idx,
                    "rejected",
                    ["unreadable_lead_time"],
                    f"Unreadable lead_time_days '{raw_lt}'",
                    raw,
                )
            )
            continue

        if raw_oo != "" and parse_number(raw_oo) is None:
            res.rejected_count += 1
            res.issues.append(
                RowIssueRecord(
                    idx,
                    "rejected",
                    ["unreadable_on_order_qty"],
                    f"Unreadable on_order_qty '{raw_oo}'",
                    raw,
                )
            )
            continue

        issue_codes: List[str] = []
        reasons: List[str] = []

        if pid in seen_ids:
            issue_codes.append("duplicate_product_id")
            reasons.append(f"Duplicate inventory row for '{pid}'; kept first occurrence")
            res.flagged_count += 1
            res.issues.append(
                RowIssueRecord(idx, "flagged", issue_codes, "; ".join(reasons), raw)
            )
            continue
        seen_ids.add(pid)

        current_stock: Optional[float] = None
        stock_is_negative = False
        if raw_stock == "":
            issue_codes.append("blank_stock")
            reasons.append("Blank current_stock: forecast only, no shortage claim")
        else:
            current_stock = float(parse_number(raw_stock) or 0.0)
            if current_stock < 0:
                stock_is_negative = True
                issue_codes.append("negative_stock")
                reasons.append(f"Negative stock ({current_stock:g}): flagged for physical stock count")

        reorder_level = 0.0
        if raw_rol == "":
            issue_codes.append("blank_reorder_level")
            reasons.append("Blank reorder_level assumed 0")
        else:
            reorder_level = max(0.0, float(parse_number(raw_rol) or 0.0))

        lead_time_days = 7
        lead_time_assumed = False
        if raw_lt == "":
            lead_time_assumed = True
            issue_codes.append("blank_lead_time_assumed_7")
            reasons.append("Blank lead_time_days: assumed 7 days")
        else:
            parsed_lt = int(round(float(parse_number(raw_lt) or 7)))
            if parsed_lt <= 0:
                lead_time_assumed = True
                lead_time_days = 7
                issue_codes.append("nonpositive_lead_time_assumed_7")
                reasons.append("Non-positive lead_time_days: assumed 7 days")
            else:
                lead_time_days = parsed_lt

        on_order_qty = 0
        if raw_oo != "":
            on_order_qty = max(0, int(round(float(parse_number(raw_oo) or 0))))

        mrp: Optional[float] = None
        if raw_mrp != "":
            parsed_mrp = parse_number(raw_mrp)
            if parsed_mrp is None or parsed_mrp <= 0:
                issue_codes.append("invalid_mrp_ignored")
                reasons.append(f"Invalid MRP '{raw_mrp}': ignored ceiling until set manually")
            else:
                mrp = round(float(parsed_mrp), 2)

        expiry_date: Optional[str] = None
        if raw_exp != "":
            parsed_exp = parse_date(raw_exp)
            if parsed_exp is None:
                issue_codes.append("invalid_expiry_date_ignored")
                reasons.append(f"Invalid expiry_date '{raw_exp}': ignored until set manually")
            else:
                expiry_date = parsed_exp.isoformat()

        if issue_codes:
            res.flagged_count += 1
            res.issues.append(
                RowIssueRecord(idx, "flagged", issue_codes, "; ".join(reasons), raw)
            )
        else:
            res.accepted_count += 1

        res.parsed_rows.append(
            {
                "product_id": pid,
                "current_stock": current_stock,
                "reorder_level": reorder_level,
                "unit_cost": round(unit_cost, 2),
                "lead_time_days": lead_time_days,
                "lead_time_assumed": int(lead_time_assumed),
                "stock_is_negative": int(stock_is_negative),
                "on_order_qty": on_order_qty,
                "mrp": mrp,
                "expiry_date": expiry_date,
            }
        )

    return res


def validate_sales_csv(
    raw_bytes: bytes,
    filename: str,
    known_product_ids: Optional[Set[str]] = None,
    user_mapping: Optional[Dict[str, Optional[str]]] = None,
) -> FileValidationResult:
    """Validate sales.csv with strict row and rupee accounting."""
    headers, rows = read_csv_headers_and_rows(raw_bytes)
    if not headers or not rows:
        return FileValidationResult(
            file_type="sales",
            filename=filename,
            status="blocked",
            block_reason="File is empty or contains no data rows.",
            column_mapping={},
        )

    mapping, missing = _resolve_mapping("sales", headers, user_mapping)
    if missing:
        return FileValidationResult(
            file_type="sales",
            filename=filename,
            status="blocked",
            block_reason=f"Missing required column(s): {', '.join(missing)}",
            column_mapping=mapping,
        )

    res = FileValidationResult(
        file_type="sales",
        filename=filename,
        status="loaded",
        block_reason=None,
        column_mapping=mapping,
    )
    seen_txns: Set[str] = set()
    has_txn_col = "transaction_id" in mapping

    for idx, raw in enumerate(rows, start=1):
        res.rows_read += 1
        raw_date = raw.get(mapping["date"], "").strip()
        pid = raw.get(mapping["product_id"], "").strip()
        raw_qty = raw.get(mapping["quantity"], "").strip()
        raw_price = raw.get(mapping["selling_price"], "").strip()
        raw_val = raw.get(mapping["sales_value"], "").strip()
        txn_id = raw.get(mapping["transaction_id"], "").strip() if has_txn_col else ""

        parsed_sales_val = parse_number(raw_val)
        if parsed_sales_val is not None:
            res.raw_sales_value += parsed_sales_val

        parsed_date = parse_flexible_date(raw_date)
        parsed_qty = parse_number(raw_qty)
        parsed_price = parse_number(raw_price)

        fatal_reasons: List[str] = []
        fatal_codes: List[str] = []
        if not pid:
            fatal_codes.append("missing_product_id")
            fatal_reasons.append("Blank product_id")
        if parsed_date is None:
            fatal_codes.append("unreadable_date")
            fatal_reasons.append(f"Unreadable date '{raw_date}'")
        if parsed_qty is None:
            fatal_codes.append("unreadable_quantity")
            fatal_reasons.append(f"Unreadable quantity '{raw_qty}'")
        if parsed_price is None or parsed_price < 0:
            fatal_codes.append("unreadable_selling_price")
            fatal_reasons.append(f"Unreadable selling_price '{raw_price}'")
        if parsed_sales_val is None:
            fatal_codes.append("unreadable_sales_value")
            fatal_reasons.append(f"Unreadable sales_value '{raw_val}'")

        if fatal_codes:
            res.rejected_count += 1
            if parsed_sales_val is not None:
                res.rejected_sales_value += parsed_sales_val
            res.issues.append(
                RowIssueRecord(idx, "rejected", fatal_codes, "; ".join(fatal_reasons), raw)
            )
            continue

        assert parsed_date is not None
        assert parsed_qty is not None
        assert parsed_price is not None
        assert parsed_sales_val is not None

        res.loaded_sales_value += parsed_sales_val

        issue_codes: List[str] = []
        reasons: List[str] = []
        is_duplicate_skipped = False
        value_mismatch = False

        # Exact duplicate transaction_id check
        if txn_id:
            if txn_id in seen_txns:
                issue_codes.append("duplicate_transaction_id")
                reasons.append(f"Duplicate transaction_id '{txn_id}'; kept first copy")
                is_duplicate_skipped = True
            else:
                seen_txns.add(txn_id)

        # sales_value != quantity * selling_price check
        expected_val = parsed_qty * parsed_price
        if not is_duplicate_skipped:
            res.qty_times_price_value += expected_val
        if abs(parsed_sales_val - expected_val) > 0.05:
            value_mismatch = True
            issue_codes.append("sales_value_mismatch")
            reasons.append(
                f"sales_value ({parsed_sales_val:.2f}) differs from quantity × price ({expected_val:.2f}); forecasting uses quantity"
            )

        # Unknown product_id check (only when products catalog was provided)
        if known_product_ids is not None and pid not in known_product_ids:
            issue_codes.append("unknown_product")
            reasons.append(f"Unknown product '{pid}' not in products.csv; kept and flagged for product details")

        disposition = "flagged" if issue_codes else "accepted"
        if disposition == "flagged":
            res.flagged_count += 1
            res.issues.append(
                RowIssueRecord(idx, "flagged", issue_codes, "; ".join(reasons), raw)
            )
        else:
            res.accepted_count += 1

        res.parsed_rows.append(
            {
                "row_number": idx,
                "date": parsed_date.isoformat(),
                "product_id": pid,
                "quantity": parsed_qty,
                "selling_price": round(parsed_price, 2),
                "sales_value": round(parsed_sales_val, 2),
                "transaction_id": txn_id or None,
                "disposition": disposition,
                "is_duplicate_skipped": int(is_duplicate_skipped),
                "value_mismatch": int(value_mismatch),
            }
        )

    res.raw_sales_value = round(res.raw_sales_value, 2)
    res.loaded_sales_value = round(res.loaded_sales_value, 2)
    res.rejected_sales_value = round(res.rejected_sales_value, 2)
    res.qty_times_price_value = round(res.qty_times_price_value, 2)
    return res
