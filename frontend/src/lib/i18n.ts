export type AppLang = "en" | "hi" | "or";

export const UI_LABELS: Record<
  AppLang,
  {
    todayTitle: string;
    marginRisk: string;
    slowCash: string;
    orderSpend: string;
    simpleView: string;
    detailedView: string;
    listen: string;
    stopAudio: string;
    boxes: string;
    daysLeft: string;
    deliveryDays: string;
    sellsPerDay: string;
    orderNow: string;
    statusSimple: Record<string, string>;
  }
> = {
  en: {
    todayTitle: "Priority Purchase & Stock Actions",
    marginRisk: "Margin at Risk",
    slowCash: "Cash in Slow & Dead Stock",
    orderSpend: "Recommended Order Spend",
    simpleView: "Simple Visual",
    detailedView: "Full Table",
    listen: "Listen",
    stopAudio: "Stop",
    boxes: "Boxes",
    daysLeft: "days stock left",
    deliveryDays: "days to deliver",
    sellsPerDay: "Sells / day",
    orderNow: "Order",
    statusSimple: {
      Critical: "Buy Today (Running Out)",
      Reorder: "Order Soon",
      Healthy: "Safe Stock",
      Slow: "Not Selling — Hold",
      Dead: "Dead Stock — Don't Buy",
      "Insufficient Data": "Too Early to Guess (<14d)",
      "Forecast Only": "Add Stock Count First",
      "Needs Stock Count": "Check Shelf Count",
    },
  },
  hi: {
    todayTitle: "आज क्या मँगवाएँ और क्या रोकें",
    marginRisk: "खतरे में मुनाफ़ा",
    slowCash: "धीमे/बंद माल में फँसा पैसा",
    orderSpend: "आज का कुल ऑर्डर खर्च",
    simpleView: "सरल कार्ड",
    detailedView: "पूरी तालिका",
    listen: "सुनें",
    stopAudio: "रोकें",
    boxes: "पेटी",
    daysLeft: "दिन का स्टॉक",
    deliveryDays: "दिन में डिलीवरी",
    sellsPerDay: "रोज़ बिक्री",
    orderNow: "मँगवाएँ",
    statusSimple: {
      Critical: "आज ही खरीदें (खत्म होने वाला)",
      Reorder: "जल्द ऑर्डर करें",
      Healthy: "स्टॉक सुरक्षित है",
      Slow: "कम बिक रहा है — न खरीदें",
      Dead: "बिल्कुल नहीं बिक रहा — रोकें",
      "Insufficient Data": "डेटा कम है (<14 दिन)",
      "Forecast Only": "स्टॉक गिनती जोड़ें",
      "Needs Stock Count": "असली स्टॉक गिनें",
    },
  },
  or: {
    todayTitle: "ଆଜି କଣ କିଣିବେ ଏବଂ କଣ ଅଟକାଇବେ",
    marginRisk: "ବିପଦରେ ଥିବା ଲାଭ",
    slowCash: "ଅଟକିଥିବା ମାଲ୍ ମୂଲ୍ୟ",
    orderSpend: "ଆଜିର ମୋଟ ଅର୍ଡର ଖର୍ଚ୍ଚ",
    simpleView: "ସରଳ କାର୍ଡ",
    detailedView: "ସମ୍ପୂର୍ଣ୍ଣ ତାଲିକା",
    listen: "ଶୁଣନ୍ତୁ",
    stopAudio: "ବନ୍ଦ କରନ୍ତୁ",
    boxes: "ପେଟି",
    daysLeft: "ଦିନର ଷ୍ଟକ୍",
    deliveryDays: "ଦିନରେ ଆସିବ",
    sellsPerDay: "ଦୈନିକ ବିକ୍ରି",
    orderNow: "ଅର୍ଡର",
    statusSimple: {
      Critical: "ଆଜି କିଣନ୍ତୁ (ସରିଯିବ)",
      Reorder: "ଶୀଘ୍ର ଅର୍ଡର କରନ୍ତୁ",
      Healthy: "ଷ୍ଟକ୍ ସୁରକ୍ଷିତ ଅଛି",
      Slow: "ଧୀରେ ବିକ୍ରି — କିଣନ୍ତୁ ନାହିଁ",
      Dead: "ବିକ୍ରି ହେଉନି — ବନ୍ଦ କରନ୍ତୁ",
      "Insufficient Data": "ତଥ୍ୟ କମ୍ (<14 ଦିନ)",
      "Forecast Only": "ଷ୍ଟକ୍ ସଂଖ୍ୟା ଯୋଗ କରନ୍ତୁ",
      "Needs Stock Count": "ଷ୍ଟକ୍ ଗଣତି କରନ୍ତୁ",
    },
  },
};
