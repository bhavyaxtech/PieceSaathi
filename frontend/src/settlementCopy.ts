import { useEffect, useState } from "react";
import type { Lang } from "./i18n";

export const copies = {
  title: ["My work register", "मेरा काम का हिसाब", "నా పని లెక్క"],
  subtitle: ["Speak your work, then settle it together.", "काम बोलकर दर्ज करें और दोनों हिसाब मिलाएँ।", "మీ పని గురించి చెప్పండి, రెండు లెక్కలు సరిపోల్చండి."],
  demo: ["Guided demo", "उदाहरण देखें", "నమూనా చూడండి"],
  start: ["Choose your language to start", "शुरू करने की भाषा चुनें", "మొదలుపెట్టడానికి భాష ఎంచుకోండి"],
  language: ["Register and voice language", "हिसाब और आवाज़ की भाषा", "లెక్క, మాటల భాష"],
  offline: ["Works without internet", "इंटरनेट के बिना चलता है", "ఇంటర్నెట్ లేకుండానే పనిచేస్తుంది"],
  load: ["Opening your register…", "हिसाब खुल रहा है…", "మీ లెక్క తెరుచుకుంటోంది…"],
  worker: ["Worker", "कामगार", "పనివారు"], contractor: ["Contractor", "ठेकेदार", "కాంట్రాక్టర్"],
  register: ["From register", "रजिस्टर से", "రిజిస్టర్ నుంచి"],
  workerSource: ["Worker’s own account", "कामगार का अपना बयान", "పనివారి స్వంత లెక్క"],
  contractorSource: ["Spoken in contractor mode", "ठेकेदार की तरफ से बोला गया", "కాంట్రాక్టర్ వైపు చెప్పినది"],
  registerSource: ["Worker read the contractor’s register", "कामगार ने रजिस्टर से बताया", "పనివారు రిజిస్టర్ నుంచి చెప్పారు"],
  voice: ["Voice desk", "बोलकर लिखें", "మాట్లాడి నమోదు చేయండి"],
  step: ["Step", "कदम", "దశ"],
  guideJob: ["Work received", "मिला हुआ काम", "పని తీసుకున్నాను"],
  guideJobQuestion: ["How many pieces did you receive, and how much per piece?", "आपको कितने पीस मिले और प्रति पीस कितने रुपये?", "ఎన్ని పీసుల పని తీసుకున్నారు? ఒక్కో పీసుకు ఎన్ని రూపాయలు?"],
  guideHandover: ["Work handed over", "सौंपा हुआ काम", "పని ఇచ్చాను"],
  guideHandoverQuestion: ["How many pieces did you hand over?", "आपने कितने पीस दिए?", "మీరు ఎన్ని పీసులు అప్పగించారు?"],
  guideAssessmentQuestion: ["How many pieces were accepted?", "कितने पीस मंजूर हुए?", "ఎన్ని పీసులు అంగీకరించారు?"],
  guideSource: ["Who is reporting the count?", "पीस की गिनती कौन बता रहा है?", "పీసుల లెక్క ఎవరు చెప్తున్నారు?"],
  guideContractor: ["Contractor is speaking", "ठेकेदार बोल रहे हैं", "కాంట్రాక్టర్ చెప్తున్నారు"],
  guideRegister: ["I’m reading the contractor’s register", "मैं ठेकेदार का रजिस्टर पढ़ रही हूँ", "కాంట్రాక్టర్ పుస్తకం చూసి చెప్తున్నాను"],
  guideWorker: ["Enter my count", "अपनी गिनती बताएं", "నా లెక్క చెప్పాలి"],
  guideSummary: ["Review the two accounts", "दोनों हिसाब देखें", "రెండు లెక్కలు చూద్దాం"],
  guideSummaryQuestion: ["Want to hear how the two counts compare?", "दोनों हिसाब का फर्क सुनना है?", "రెండు లెక్కల తేడా వినాలా?"],
  moreActions: ["More actions", "और विकल्प", "మరిన్ని ఎంపికలు"],
  skipOptional: ["Skip this detail", "यह जानकारी छोड़ें", "ఈ వివరాన్ని వదిలేయండి"],
  spokenExample: ["You can say", "आप कह सकते हैं", "ఇలా చెప్పవచ్చు"],
  idle: ["Tap to speak", "बोलने के लिए दबाएँ", "మాట్లాడటానికి నొక్కండి"],
  starting: ["Opening microphone", "माइक खुल रहा है", "మైక్ తెరుచుకుంటోంది"],
  recording: ["Listening · Tap to stop", "सुन रहा है · रोकने के लिए दबाएँ", "వింటోంది · ఆపడానికి నొక్కండి"],
  processing: ["Understanding your words…", "आपकी बात समझ रहा है…", "మీ మాటలను అర్థం చేసుకుంటోంది…"],
  speaking: ["Reading back · Tap to speak", "पढ़ रहा है · बोलने के लिए दबाएँ", "చదువుతోంది · మాట్లాడటానికి నొక్కండి"],
  blocked: ["Microphone unavailable. Try an example or type instead.", "माइक उपलब्ध नहीं है। उदाहरण आज़माएँ या लिखकर भेजें।", "మైక్ అందుబాటులో లేదు. ఉదాహరణ వాడండి లేదా రాసి పంపండి."],
  replay: ["Hear again", "फिर सुनें", "మళ్లీ వినండి"],
  answer: ["Review and confirm", "सुनें और पुष्टि करें", "విని నిర్ధారించండి"],
  yes: ["Yes, save", "हाँ, दर्ज करें", "అవును, నమోదు చేయండి"], no: ["No", "नहीं", "కాదు"],
  cancel: ["Cancel draft", "मसौदा रद्द करें", "ముసాయిదా రద్దు"],
  editQuantity: ["Change quantity", "पीस की संख्या बदलें", "ముక్కల సంఖ్య మార్చండి"],
  editRate: ["Change rate", "प्रति पीस दर बदलें", "ఒక్కో ముక్క ధర మార్చండి"],
  example: ["Try this spoken example", "यह बोला गया उदाहरण आज़माएँ", "ఈ మాటల ఉదాహరణ వాడండి"],
  type: ["Type instead", "लिखकर भेजें", "రాసి పంపండి"],
  hint: ["Use short, complete phrases. PieceSaathi will ask if it needs another detail.", "छोटे, पूरे वाक्य लिखें या बोलें। कुछ और चाहिए तो पीस साथी पूछेगा।", "చిన్న వాక్యాల్లో చెప్పండి లేదా రాయండి. ఇంకో వివరమైతే పీస్ సాథీ అడుగుతుంది."],
  send: ["Send", "भेजें", "పంపండి"], heard: ["What I heard", "क्या सुना", "విన్నది"],
  next: ["What to record", "क्या दर्ज करें", "ఏది నమోదు చేయాలి"],
  job: ["Job card", "काम की पर्ची", "పని చీటీ"], new: ["New job", "नया काम", "కొత్త పని"],
  handover: ["Handover", "काम सौंपना", "పని అప్పగింత"], assessment: ["Contractor’s account", "ठेकेदार का हिसाब", "కాంట్రాక్టర్ లెక్క"],
  deduction: ["Reported deduction", "बताई गई कटौती", "చెప్పిన కోత"], review: ["Review deduction", "कटौती की समीक्षा", "కోత సమీక్ష"],
  payment: ["Record receipt", "मिली रकम दर्ज करें", "అందిన డబ్బు"],
  summary: ["Explain settlement", "हिसाब सुनाएँ", "లెక్క వివరించండి"], slip: ["Settlement slip", "हिसाब की पर्ची", "లెక్కల చీటీ"],
  terms: ["Assigned work", "मिला हुआ काम", "ఇచ్చిన పని"], rate: ["Rate per piece", "प्रति पीस दर", "పీసుకు ధర"],
  due: ["Due date", "देने की तारीख", "ఇవ్వాల్సిన తేదీ"], expected: ["Value if all accepted", "सभी मंजूर हों तो रकम", "అన్నీ అంగీకరిస్తే మొత్తం"],
  delivered: ["Handed over", "सौंपे गए पीस", "పూర్తి చేసిన పీసులు"], accepted: ["Accepted", "मंजूर", "అంగీకరించిన పీసులు"],
  pending: ["Pending pieces", "बाकी पीस", "ఇంకా తేలని పీసులు"], disputed: ["Disputed pieces", "विवाद वाले पीस", "వివాదంలో ఉన్న పీసులు"],
  unknown: ["Unknown", "पता नहीं", "తెలియదు"], unclassified: ["Status unclear", "स्थिति साफ़ नहीं", "స్థితి తెలియదు"],
  completedValue: ["Completed work value", "किए गए काम की कीमत", "చేసిన పని విలువ"],
  acceptedValue: ["Accepted work value", "स्वीकृत काम की कीमत", "అంగీకరించిన పని విలువ"],
  agreedDeductions: ["Agreed deductions", "सहमति वाली कटौती", "అంగీకరించిన కోతలు"],
  completedBalance: ["Outstanding balance", "बाकी भुगतान", "ఇంకా రావాల్సిన డబ్బు"],
  dueNotSet: ["Not set", "तय नहीं", "నిర్ణయించలేదు"],
  draftJobValues: ["New job draft", "नए काम का मसौदा", "కొత్త పని ముసాయిదా"],
  paymentDetails: ["Payment date and contractor", "भुगतान की तारीख और ठेकेदार", "చెల్లింపు తేదీ, కాంట్రాక్టర్"],
  contractorName: ["Contractor name", "ठेकेदार का नाम", "కాంట్రాక్టర్ పేరు"],
  paymentDate: ["Expected payment date", "भुगतान की तारीख", "చెల్లించాల్సిన తేదీ"],
  paymentOverdue: ["Payment date passed", "भुगतान की तारीख बीत गई", "చెల్లింపు తేదీ దాటింది"],
  paymentUpcoming: ["Payment upcoming", "भुगतान की तारीख आने वाली है", "చెల్లింపు తేదీ దగ్గరలో ఉంది"],
  paymentPaid: ["Worker balance cleared", "कामगार का बकाया चुक गया", "పనివారి బాకీ తీరింది"],
  paymentPartial: ["Partly paid", "कुछ भुगतान हुआ", "కొంత డబ్బు అందింది"],
  saveDetails: ["Save details", "जानकारी सहेजें", "వివరాలు సేవ్ చేయండి"],
  shareWork: ["Share work statement", "हिसाब साझा करें", "లెక్క పంచుకోండి"],
  statementTitle: ["PieceSaathi · Work statement", "पीस साथी · काम का हिसाब", "పీస్ సాతి — పని లెక్క"],
  handoverRecorded: ["Completed work recorded on", "पूरा काम दर्ज करने की तारीख", "పూర్తి చేసిన పని నమోదు తేదీ"],
  downloadStatement: ["Download PDF", "PDF डाउनलोड करें", "PDF డౌన్‌లోడ్ చేయండి"],
  nativeShare: ["Share using this device", "इस डिवाइस से साझा करें", "ఈ పరికరంతో పంచుకోండి"],
  statementUpdated: ["The record changed. Review the updated statement, then share again.", "हिसाब बदला है। नया संदेश देखकर फिर साझा करें।", "లెక్క మారింది. కొత్త వివరాలు చూసి మళ్లీ పంచుకోండి."],
  sharePreview: ["Preview text to share", "साझा करने का संदेश देखें", "పంచుకునే సందేశం చూడండి"],
  copyStatement: ["Copy text", "संदेश कॉपी करें", "సందేశం కాపీ చేయండి"],
  statementCopied: ["Text copied", "संदेश कॉपी हुआ", "సందేశం కాపీ అయింది"],
  whatsApp: ["Open WhatsApp", "WhatsApp खोलें", "WhatsApp తెరవండి"],
  askByVoice: ["Tap to talk or ask a question", "बोलने या सवाल पूछने के लिए दबाएँ", "చెప్పడానికి లేదా అడగడానికి నొక్కండి"],
  paymentToday: ["Expected today", "आज मिलने हैं", "ఈరోజు రావాలి"],
  reminderRecorded: ["According to your saved records", "आपके दर्ज हिसाब से", "మీరు నమోదు చేసిన లెక్క ప్రకారం"],
  paymentReminders: ["Open payment reminders", "बाकी भुगतान की याद", "బాకీ చెల్లింపు గుర్తులు"],
  listenReminders: ["Hear reminders", "रिमाइंडर सुनें", "గుర్తులు వినండి"],
  chooseAfterDraft: ["Save or cancel your draft before opening a card.", "पर्ची खोलने से पहले मौजूदा जानकारी दर्ज या रद्द करें।", "చీటీ తెరవడానికి ముందు ఇప్పటి పనిని సేవ్ లేదా రద్దు చేయండి."],
  shareByVoice: ["Say ‘read the slip’ or ‘open WhatsApp’", "पर्ची सुनाइए या व्हाट्सएप खोलिए बोलें", "చీటీ వినిపించండి లేదా వాట్సాప్ తెరవండి అని చెప్పండి"],
  approveShare: ["Open the preview in WhatsApp? Say yes or no.", "व्हाट्सएप में संदेश खोलें? हाँ या नहीं कहें।", "ఈ లెక్కను వాట్సాప్‌లో తెరవాలా? అవును లేదా కాదు అని చెప్పండి."],
  guided: ["Use with your voice", "बोलकर इस्तेमाल करें", "మాటలతో వాడండి"],
  exitVoice: ["Exit voice mode", "बोलकर इस्तेमाल बंद करें", "మాటల విధానం ఆపండి"],
  pauseVoice: ["Pause listening", "सुनना रोकें", "వినడం ఆపండి"],
  resumeVoice: ["Resume listening", "फिर से बोलें", "మళ్లీ మాట్లాడండి"],
  stopVoice: ["Stop audio", "आवाज़ रोकें", "మాట ఆపండి"],
  browserReminder: ["Enable browser reminders while open", "पेज खुला होने पर ब्राउज़र रिमाइंडर चालू करें", "పేజీ తెరిచి ఉన్నప్పుడు బ్రౌజర్ గుర్తులు అనుమతించండి"],
  undoCorrection: ["Undo a correction", "सुधार वापस लें", "సవరణ వెనక్కి తీసుకోండి"],
  workerRecord: ["Calculated from your saved work and payment records", "आपके दर्ज काम और भुगतान के हिसाब से", "మీరు నమోదు చేసిన పని, చెల్లింపుల లెక్క ప్రకారం"],
  missingContractorBalance: ["No accepted piece count is saved for this job. Record the contractor’s accepted count to compare the two accounts.", "इस काम के लिए मंजूर पीस की गिनती दर्ज नहीं है। दोनों हिसाब मिलाने के लिए ठेकेदार की मंजूर गिनती दर्ज करें।", "ఈ పనికి అంగీకరించిన పీసుల సంఖ్య ఇంకా నమోదు కాలేదు. రెండు లెక్కలను పోల్చడానికి కాంట్రాక్టర్ అంగీకరించిన పీసుల సంఖ్య నమోదు చేయండి."],
  missingWorkerBalance: ["Record how many pieces you handed over to see your balance.", "अपनी बाकी रकम देखने के लिए सौंपे गए पीस की गिनती दर्ज करें।", "మీకు ఇంకా రావాల్సిన డబ్బు చూడడానికి మీరు ఇచ్చిన పీసుల సంఖ్య నమోదు చేయండి."],
  comparisonIncomplete: ["The two accounts can be compared after both the worker’s handover and the contractor’s accepted count are recorded.", "तुलना के लिए सौंपे गए और ठेकेदार के मंजूर किए गए पीस दर्ज करें।", "పనివారు అప్పగించిన పీసుల సంఖ్య, కాంట్రాక్టర్ అంగీకరించిన పీసుల సంఖ్య నమోదు చేసిన తర్వాత రెండు లెక్కలను పోల్చవచ్చు."],
  accountGap: ["Piece and value gap (worker minus contractor)", "पीस और रकम का अंतर (कामगार का हिसाब घटा ठेकेदार का)", "పీసుల, విలువ తేడా"],
  balanceDifference: ["Remaining balance difference (worker minus contractor)", "बाकी रकम में अंतर (कामगार की रकम में से ठेकेदार की रकम घटाकर)", "బాకీ తేడా"],
  unclassifiedValue: ["Work with no reported status", "बिना दर्ज स्थिति वाला काम", "లెక్క తేలని పీసులు"],
  payableBalance: ["Outstanding for contractor-accepted work", "स्वीकृत काम का बाकी भुगतान", "అంగీకరించిన పని ప్రకారం ఇంకా రావాల్సిన డబ్బు"],
  excessPay: ["Received above current accepted payable", "अभी स्वीकृत देय रकम से अधिक मिला", "అంగీకరించిన లెక్క కంటే ఎక్కువగా అందిన డబ్బు"],
  slipOverview: ["Work status at a glance", "काम की स्थिति एक नज़र में", "పని స్థితి ఒక చూపులో"],
  countShort: ["Handed-over pieces with no status", "सौंपे गए पीस जिनकी स्थिति दर्ज नहीं है", "స్థితి నమోదు కాని అప్పగించిన పీసులు"],
  countOver: ["Pieces reported above the handover count", "सौंपी गई गिनती से ज़्यादा दर्ज पीस", "అప్పగించిన లెక్క కంటే ఎక్కువగా నమోదైన పీసులు"],
  checkBothCounts: ["Check both piece counts", "दोनों गिनतियाँ जाँचें", "రెండు లెక్కలు ఒకసారి చూసుకోండి"],
  reportedCount: ["Total reported by contractor", "ठेकेदार के हिसाब में कुल पीस", "కాంట్రాక్టర్ లెక్కలో మొత్తం పీసులు"],
  handoverMissing: ["Record how many pieces you handed over to compare both accounts.", "दोनों हिसाब मिलाने के लिए सौंपे गए पीस दर्ज करें।", "రెండు లెక్కలు సరిపోల్చడానికి మీరు ఇచ్చిన పీసుల సంఖ్య నమోదు చేయండి."],
  received: ["Payment received", "मिली रकम", "అందిన డబ్బు"], contractorNet: ["Contractor’s net figure", "ठेकेदार के हिसाब की रकम", "కాంట్రాక్టర్ లెక్కలో మొత్తం"],
  open: ["Awaiting review", "जाँच बाकी", "ఇంకా పరిశీలించాలి"], agreed: ["Worker agreed", "कामगार सहमत", "పనివారు అంగీకరించారు"],
  disputedStatus: ["Worker disputes", "कामगार असहमत", "పనివారు ఒప్పుకోలేదు"],
  history: ["Event history", "बदलाव का हिसाब", "మార్పుల చరిత్ర"], corrected: ["Correction", "सुधार", "సవరణ"],
  jobList: ["Saved job cards", "दर्ज पर्चियाँ", "సేవ్ చేసిన చీటీలు"], batch: ["Job card", "काम की पर्ची", "పని చీటీ"],
  openCard: ["Open", "खोलें", "తెరవండి"],
  cardOpen: ["Open now", "अभी खुली है", "ఇప్పుడు తెరిచి ఉంది"],
  finishBeforeSwitch: ["Save or cancel the current entry to open another card.", "दूसरी पर्ची खोलने के लिए मौजूदा जानकारी दर्ज या रद्द करें।", "మరో చీటీ తెరవడానికి ఇప్పటి వివరాలు నమోదు చేయండి లేదా రద్దు చేయండి."],
  empty: ["Your first job will appear here after you confirm it.", "पुष्टि के बाद पहला काम यहाँ दिखेगा।", "నిర్ధారించిన తరువాత మొదటి పని ఇక్కడ కనిపిస్తుంది."],
  back: ["Back to work register", "काम के हिसाब पर जाएँ", "పని లెక్కకు తిరిగి వెళ్లండి"],
  print: ["Print or save PDF", "छापें या पीडीएफ़ सहेजें", "ముద్రించండి లేదా పీడీఎఫ్‌గా దాచండి"],
  slipNote: ["Worker’s record. Reported claims, acknowledgments and receipts are shown separately.", "कामगार का हिसाब। बताए गए दावे, सहमति और मिली रकम अलग-अलग हैं।", "పనివారి లెక్క. చెప్పిన వివరాలు, అంగీకారాలు, అందిన డబ్బు విడిగా చూపించాం."],
  changed: ["The register changed in another tab. Review the refreshed prompt before trying again.", "दूसरे टैब में हिसाब बदला। फिर कोशिश करने से पहले नया सवाल सुनें।", "మరో ట్యాబ్‌లో లెక్క మారింది. మళ్లీ ప్రయత్నించే ముందు కొత్త ప్రశ్న వినండి."],
  unavailable: ["Couldn’t load this record. Try again.", "हिसाब नहीं खुला। फिर कोशिश करें।", "లెక్క తెరుచుకోలేదు. మళ్లీ ప్రయత్నించండి."],
  audioError: ["Couldn’t play the reply. Try Hear again.", "जवाब नहीं बजा। फिर सुनें दबाएँ।", "జవాబు వినిపించలేదు. మళ్లీ వినండి నొక్కండి."],
  sourceLabel: ["Source", "स्रोत", "మూలం"],
} as const;

export type SettlementCopy = keyof typeof copies;
export function say(lang: Lang, key: SettlementCopy): string {
  return copies[key][lang === "hi" ? 1 : 2];
}

const LANGUAGE_KEY = "piecesaathi.settlement.language";

export function useSettlementLanguage(language: Lang | undefined, page: "title" | "slip", selected?: Lang) {
  const [saved] = useState<Lang | undefined>(() => {
    try {
      const value = localStorage.getItem(LANGUAGE_KEY);
      return value === "hi" || value === "te" ? value : undefined;
    } catch { return undefined; }
  });
  const lang = language ?? selected ?? saved ?? "hi";

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = `PieceSaathi · ${say(lang, page)}`;
    if (language) {
      try { localStorage.setItem(LANGUAGE_KEY, language); } catch { /* language stays in the session */ }
    }
  }, [lang, language, page]);

  return lang;
}

export function roleSource(role: "worker" | "contractor" | "register"): SettlementCopy {
  return `${role}Source`;
}
