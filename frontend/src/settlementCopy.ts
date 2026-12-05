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
