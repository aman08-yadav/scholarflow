export type Locale = "en" | "hi" | "pa";

export const TRANSLATIONS: Record<Locale, Record<string, string>> = {
  en: {
    appTitle: "ScholarFlow",
    tagline: "OCR Document Verification & Explainable Scholarship Eligibility",
    disclaimerTitle: "Authenticity & AI Advisory Notice",
    disclaimerBody:
      "OCR extraction and consistency checks do NOT prove document authenticity. Only a match against an authorised issuing source yields SOURCE_VERIFIED. Automated recommendations are advisory only; a human reviewer makes the final decision.",
    applicantPortal: "Applicant Portal",
    reviewerWorkspace: "Reviewer Workspace",
    adminConsole: "Admin Console",
    auditLog: "Audit & Compliance",
    login: "Sign In",
    register: "Register",
    uploadDocument: "Upload Document",
    evaluateEligibility: "Evaluate Eligibility",
    downloadReport: "Download Report (PDF)",
  },
  hi: {
    appTitle: "स्कॉलरफ्लो (ScholarFlow)",
    tagline: "OCR दस्तावेज़ सत्यापन एवं व्याख्यात्मक छात्रवृत्ति पात्रता मंच",
    disclaimerTitle: "प्रामाणिकता एवं AI सलाहकार सूचना",
    disclaimerBody:
      "OCR निष्कर्षण और संगति जांच दस्तावेज़ की प्रामाणिकता सिद्ध नहीं करते हैं। केवल अधिकृत स्रोत से मिलान होने पर ही SOURCE_VERIFIED प्राप्त होता है। अंतिम निर्णय मानव समीक्षक द्वारा किया जाता है।",
    applicantPortal: "आवेदक पोर्टल",
    reviewerWorkspace: "समीक्षक कार्यक्षेत्र",
    adminConsole: "प्रशासन कंसोल",
    auditLog: "ऑडिट एवं अनुपालन",
    login: "लॉग इन करें",
    register: "पंजीकरण करें",
    uploadDocument: "दस्तावेज़ अपलोड करें",
    evaluateEligibility: "पात्रता का मूल्यांकन करें",
    downloadReport: "रिपोर्ट डाउनलोड करें (PDF)",
  },
  pa: {
    appTitle: "ਸਕਾਲਰਫਲੋ (ScholarFlow)",
    tagline: "OCR ਦਸਤਾਵੇਜ਼ ਤਸਦੀਕ ਅਤੇ ਵਿਆਖਿਆਯੋਗ ਵਜ਼ੀਫ਼ਾ ਯੋਗਤਾ ਪਲੇਟਫਾਰਮ",
    disclaimerTitle: "ਪ੍ਰਮਾਣਿਕਤਾ ਅਤੇ AI ਸਲਾਹਕਾਰ ਸੂਚਨਾ",
    disclaimerBody:
      "OCR ਅਤੇ ਇਕਸਾਰਤਾ ਜਾਂਚ ਦਸਤਾਵੇਜ਼ ਦੀ ਅਸਲੀਅਤ ਸਾਬਤ ਨਹੀਂ ਕਰਦੇ। ਸਿਰਫ਼ ਅਧਿਕਾਰਤ ਸਰੋਤ ਨਾਲ ਮੇਲ ਖਾਣ 'ਤੇ ਹੀ SOURCE_VERIFIED ਮਿਲਦਾ ਹੈ। ਅੰਤਿਮ ਫੈਸਲਾ ਮਨੁੱਖੀ ਸਮੀਖਿਅਕ ਕਰਦਾ ਹੈ।",
    applicantPortal: "ਬਿਨੈਕਾਰ ਪੋਰਟਲ",
    reviewerWorkspace: "ਸਮੀਖਿਅਕ ਵਰਕਸਪੇਸ",
    adminConsole: "ਐਡਮਿਨ ਕੰਸੋਲ",
    auditLog: "ਆਡਿਟ ਅਤੇ ਪਾਲਣਾ",
    login: "ਸਾਈਨ ਇਨ ਕਰੋ",
    register: "ਰਜਿਸਟਰ ਕਰੋ",
    uploadDocument: "ਦਸਤਾਵੇਜ਼ ਅੱਪਲੋਡ ਕਰੋ",
    evaluateEligibility: "ਯੋਗਤਾ ਦਾ ਮੁਲਾਂਕਣ ਕਰੋ",
    downloadReport: "ਰਿਪੋਰਟ ਡਾਊਨਲੋਡ ਕਰੋ (PDF)",
  },
};
