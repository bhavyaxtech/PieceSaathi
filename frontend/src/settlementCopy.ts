import type { Lang } from "./i18n";

export const copies = {
  title: ["My work register", "मेरा काम का हिसाब", "నా పని లెక్క"],
  subtitle: ["Speak your work, then settle it together.", "काम बोलकर दर्ज करें और दोनों हिसाब मिलाएँ।", "మీ పని గురించి చెప్పండి, రెండు లెక్కలు సరిపోల్చండి."],
  demo: ["Guided demo", "उदाहरण देखें", "నమూనా చూడండి"],
  start: ["Choose your language to start", "शुरू करने की भाषा चुनें", "మొదలుపెట్టడానికి భాష ఎంచుకోండి"],
  offline: ["On-device server · No cloud key needed", "स्थानीय सर्वर · क्लाउड कुंजी की ज़रूरत नहीं", "స్థానిక సర్వర్ · క్లౌడ్ కీ అవసరం లేదు"],
  load: ["Opening your register…", "हिसाब खुल रहा है…", "మీ లెక్క తెరుచుకుంటోంది…"],
  worker: ["Worker", "कामगार", "పనివారు"], contractor: ["Contractor", "ठेकेदार", "కాంట్రాక్టర్"],
  register: ["From register", "रजिस्टर से", "రిజిస్టర్ నుంచి"],
  workerSource: ["Worker’s own account", "कामगार का अपना बयान", "పనివారి స్వంత లెక్క"],
  contractorSource: ["Spoken in contractor mode", "ठेकेदार की तरफ से बोला गया", "కాంట్రాక్టర్ వైపు చెప్పినది"],
  registerSource: ["Worker read the contractor’s register", "कामगार ने रजिस्टर से बताया", "పనివారు రిజిస్టర్ నుంచి చెప్పారు"],
  voice: ["Voice desk", "बोलकर लिखें", "మాట్లాడి నమోదు చేయండి"],
  idle: ["Tap to speak", "बोलने के लिए दबाएँ", "మాట్లాడటానికి నొక్కండి"],
  starting: ["Opening microphone", "माइक खुल रहा है", "మైక్ తెరుచుకుంటోంది"],
  recording: ["Listening · Tap to stop", "सुन रहा है · रोकने के लिए दबाएँ", "వింటోంది · ఆపడానికి నొక్కండి"],
  processing: ["Understanding your words…", "आपकी बात समझ रहा है…", "మీ మాటలను అర్థం చేసుకుంటోంది…"],
  speaking: ["Reading back · Tap to speak", "पढ़ रहा है · बोलने के लिए दबाएँ", "చదువుతోంది · మాట్లాడటానికి నొక్కండి"],
  blocked: ["Microphone unavailable. Try an example or the text fallback.", "माइक उपलब्ध नहीं है। उदाहरण या लिखने का विकल्प आज़माएँ।", "మైక్ అందుబాటులో లేదు. ఉదాహరణ లేదా టెక్స్ట్ వాడండి."],
  replay: ["Hear again", "फिर सुनें", "మళ్లీ వినండి"],
  answer: ["Review and confirm", "सुनें और पुष्टि करें", "విని నిర్ధారించండి"],
  yes: ["Yes, save", "हाँ, दर्ज करें", "అవును, నమోదు చేయండి"], no: ["No", "नहीं", "కాదు"],
  cancel: ["Cancel draft", "मसौदा रद्द करें", "ముసాయిదా రద్దు"],
  example: ["Try this spoken example", "यह बोला गया उदाहरण आज़माएँ", "ఈ మాటల ఉదాహరణ వాడండి"],
  type: ["Text fallback", "लिखने का विकल्प", "టెక్స్ట్ ఎంపిక"],
  hint: ["Speak in short, complete phrases. PieceSaathi will ask if it needs another detail.", "छोटे, पूरे वाक्य बोलें। कोई और बात चाहिए तो पीस साथी पूछेगा।", "చిన్న పూర్తి వాక్యాల్లో చెప్పండి. మరో వివరమైతే పీస్ సాథీ అడుగుతుంది."],
  send: ["Send", "भेजें", "పంపండి"], heard: ["What I heard", "क्या सुना", "విన్నది"],
  next: ["What to record", "क्या दर्ज करें", "ఏది నమోదు చేయాలి"],
  job: ["Job card", "काम की पर्ची", "పని చీటీ"], new: ["New job", "नया काम", "కొత్త పని"],
  handover: ["Handover", "काम सौंपना", "పని అప్పగింత"], assessment: ["Contractor’s account", "ठेकेदार का हिसाब", "కాంట్రాక్టర్ లెక్క"],
  deduction: ["Reported deduction", "बताई गई कटौती", "చెప్పిన కోత"], review: ["Review deduction", "कटौती की समीक्षा", "కోత సమీక్ష"],
  payment: ["Record receipt", "मिली रकम दर्ज करें", "అందిన డబ్బు నమోదు"],
  summary: ["Explain settlement", "हिसाब सुनाएँ", "లెక్కను వివరించండి"], slip: ["Settlement slip", "हिसाब पर्ची", "లెక్కల చీటీ"],
  terms: ["Assigned work", "मिला हुआ काम", "ఇచ్చిన పని"], rate: ["Rate per piece", "प्रति पीस दर", "పీసుకు ధర"],
  due: ["Due date", "देने की तारीख", "ఇవ్వాల్సిన తేదీ"], expected: ["Value if all accepted", "सभी मंजूर हों तो रकम", "అన్నీ అంగీకరిస్తే మొత్తం"],
  delivered: ["Handed over", "सौंपे गए पीस", "అప్పగించిన పీసులు"], accepted: ["Accepted", "मंजूर", "అంగీకరించినవి"],
  pending: ["Pending pieces", "बाकी पीस", "పెండింగ్ పీసులు"], disputed: ["Disputed pieces", "विवाद वाले पीस", "వివాదంలో ఉన్న పీసులు"],
  unknown: ["Unknown", "पता नहीं", "తెలియదు"], unclassified: ["Status unclear", "स्थिति साफ़ नहीं", "స్థితి తెలియదు"],
  countConflict: ["The reported counts exceed the worker’s handover. Check both accounts.", "बताए गए पीस सौंपे गए पीस से ज़्यादा हैं। दोनों हिसाब देखें।", "చెప్పిన లెక్క అప్పగించిన పీసుల కంటే ఎక్కువ. రెండు లెక్కలు చూడండి."],
  received: ["Payment received", "मिली रकम", "అందిన డబ్బు"], contractorNet: ["Contractor’s net figure", "ठेकेदार के हिसाब की रकम", "కాంట్రాక్టర్ లెక్కలో మొత్తం"],
  open: ["Awaiting review", "जाँच बाकी", "సమీక్ష పెండింగ్"], agreed: ["Worker agreed", "कामगार सहमत", "పనివారు అంగీకరించారు"],
  disputedStatus: ["Worker disputes", "कामगार असहमत", "పనివారు ఒప్పుకోలేదు"],
  history: ["Event history", "बदलाव का हिसाब", "మార్పుల చరిత్ర"], corrected: ["Correction", "सुधार", "సవరణ"],
  jobList: ["Saved job cards", "दर्ज काम की पर्चियाँ", "భద్రపరిచిన పని చీటీలు"], batch: ["Job card", "काम की पर्ची", "పని చీటీ"],
  empty: ["Your first job will appear here after you confirm it.", "पुष्टि के बाद पहला काम यहाँ दिखेगा।", "నిర్ధారించిన తరువాత మొదటి పని ఇక్కడ కనిపిస్తుంది."],
  back: ["Back to work register", "काम के हिसाब पर जाएँ", "పని లెక్కకు తిరిగి వెళ్ళండి"],
  print: ["Print or save PDF", "प्रिंट करें या PDF सहेजें", "ప్రింట్ లేదా PDFగా సేవ్"],
  slipNote: ["Worker’s record. Reported claims, acknowledgments and receipts are shown separately.", "कामगार का रिकॉर्ड। बताए गए दावे, सहमति और मिली रकम अलग-अलग हैं।", "పనివారి రికార్డు. చెప్పిన వివరాలు, అంగీకారాలు, అందిన డబ్బు విడిగా చూపించాం."],
  changed: ["The register changed in another tab. Review the refreshed prompt before trying again.", "दूसरे टैब में हिसाब बदला। फिर कोशिश करने से पहले नया सवाल सुनें।", "మరో ట్యాబ్‌లో లెక్క మారింది. మళ్లీ ప్రయత్నించే ముందు కొత్త ప్రశ్న వినండి."],
  unavailable: ["Couldn’t load this record. Try again.", "हिसाब नहीं खुला। फिर कोशिश करें।", "లెక్క తెరుచుకోలేదు. మళ్లీ ప్రయత్నించండి."],
  audioError: ["Couldn’t play the reply. Try Hear again.", "जवाब नहीं बजा। फिर सुनें दबाएँ।", "జవాబు వినిపించలేదు. మళ్లీ వినండి నొక్కండి."],
  sourceLabel: ["Source", "स्रोत", "మూలం"],
} as const;

export type SettlementCopy = keyof typeof copies;
export function say(lang: Lang | "en", key: SettlementCopy): string {
  return copies[key][lang === "hi" ? 1 : lang === "te" ? 2 : 0];
}

export function roleSource(role: "worker" | "contractor" | "register"): SettlementCopy {
  return `${role}Source`;
}
