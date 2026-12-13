from dataclasses import asdict
import re
from uuid import uuid4

from ..nlu.numbers import numbers_in
from .domain import MAX_RUPEES, Change, count_check, current_events
from .language import SPOKEN_LABELS, TERMS, extract, is_piece_count, money, normalize, number, spoken_date

COPY = {
    "statement_share_confirm": ("Open this statement in WhatsApp? Say yes or no.", "यह हिसाब व्हाट्सएप में खोलें? हाँ या नहीं कहें।", "ఈ లెక్కను వాట్సాప్‌లో తెరవాలా? అవును లేదా కాదు అని చెప్పండి."),
    "voice_job_value": ("Value at the agreed rate", "तय दर पर काम की कीमत", "ఒప్పుకున్న ధర ప్రకారం పని విలువ"),
    "voice_menu": ("Hello! Say new work, record pieces, record payment, or ask what is still owed.", "नमस्ते! नया काम, सौंपे गए पीस, मिला भुगतान, या बकाया पूछिए।", "నమస్తే! కొత్త పని నమోదు చేయాలా, ఇచ్చిన పీసులు లేదా అందిన డబ్బు నమోదు చేయాలా? ఇంకా ఎంత బాకీ ఉందో కూడా అడగండి."),
    "voice_retry": ("I couldn’t hear that. Please try again.", "साफ़ सुनाई नहीं दिया। फिर से बोलिए।", "సరిగ్గా వినిపించలేదు. మళ్లీ చెప్పండి."),
    "voice_card_list": ("Saved cards: {cards}. Say card and its number to open one.", "सहेजी गई पर्चियाँ: {cards}। पर्ची खोलने के लिए उसका नंबर बोलिए।", "సేవ్ చేసిన చీటీలు: {cards}. తెరవడానికి చీటీ నంబర్ చెప్పండి."),
    "voice_cards_empty": ("There are no saved cards yet. Say new work to start.", "अभी कोई पर्ची नहीं है। शुरू करने के लिए नया काम बोलिए।", "ఇంకా చీటీలు లేవు. మొదలుపెట్టడానికి కొత్త పని అని చెప్పండి."),
    "voice_no_back": ("You are at the first step. Say cancel to leave this entry.", "आप पहले चरण पर हैं। बाहर जाने के लिए रद्द कहिए।", "ఇది మొదటి అడుగు. ఇక్కడి నుంచి వెళ్లడానికి రద్దు అని చెప్పండి."),
    "voice_change": ("Tell me what should change, and say the old and new values.", "क्या बदलना है? पुरानी और नई जानकारी बोलिए।", "ఏది మార్చాలి? పాతది, కొత్తది చెప్పండి."),
    "voice_next_handover": ("When ready, say how many pieces you handed over.", "जब तैयार हों, बताइए कितने पीस सौंपे।", "సిద్ధమైనప్పుడు ఎన్ని పీసులు ఇచ్చారో చెప్పండి."),
    "voice_next_options": ("You can record a payment, enter the contractor’s count, or ask what is owed.", "आप मिला भुगतान या ठेकेदार की गिनती दर्ज कर सकते हैं, या बाकी रकम पूछ सकते हैं।", "అందిన డబ్బు లేదా కాంట్రాక్టర్ లెక్క నమోదు చేయండి. ఇంకా ఎంత రావాలో కూడా అడగవచ్చు."),
    "undo_unavailable": ("There is no correction to undo for this account.", "इस हिसाब में वापस लेने के लिए कोई सुधार नहीं है।", "ఈ లెక్కలో వెనక్కి తీసుకోవడానికి సవరణ లేదు."),
    "undo_prompt": ("Restore the previous value? {details}", "पुरानी जानकारी वापस दर्ज करें? {details}", "పాత వివరాలు తిరిగి నమోదు చేయాలా? {details}"),
    "draft_corrected": ("Draft updated. {next}", "मसौदे में बदलाव हुआ। {next}", "ముసాయిదా మార్చాను. {next}"),
    "clarify_correction": ("Which value should change? Say the field and the old and new values.", "क्या बदलना है? जानकारी का नाम, पुरानी और नई संख्या बताइए।", "ఏది మార్చాలి? వివరంతో పాటు పాత సంఖ్య, కొత్త సంఖ్య చెప్పండి."),
    "saved_receipts": ("Recorded payments across your saved cards total {amount}.", "सहेजी गई पर्चियों में कुल {amount} मिलना दर्ज है।", "సేవ్ చేసిన చీటీలలో మొత్తం {amount} అందినట్లు నమోదైంది."),
    "question_resume": ("To continue the entry: {prompt}", "दर्ज करना जारी रखें। {prompt}", "ఇక పని వివరాలు కొనసాగిద్దాం. {prompt}"),
    "question_no_saved": ("There are no saved job cards to check yet. You can continue this job.", "अभी कोई काम की पर्ची दर्ज नहीं है। आप इस काम की जानकारी देना जारी रख सकते हैं।", "చూడడానికి సేవ్ చేసిన పని చీటీ ఇంకా లేదు. ఈ పని వివరాలు చెప్పడం కొనసాగించండి."),
    "question_choose_card": ("Which saved card should I check? Say its number with your question, or ask about all saved cards.", "कौन सी पर्ची देखें? सवाल के साथ पर्ची का नंबर बताइए, या सभी पर्चियों का हिसाब पूछिए।", "ఏ చీటీ లెక్క చూడాలి? ప్రశ్నతో పాటు చీటీ నంబర్ చెప్పండి, లేదా అన్ని చీటీల లెక్క అడగండి."),
    "question_card": ("Saved card {card}.", "सहेजी गई पर्ची {card}।", "సేవ్ చేసిన చీటీ {card}."),
    "answer_received": ("You recorded receiving {amount}.", "आपके हिसाब में {amount} मिलना दर्ज है।", "మీ లెక్కలో {amount} అందినట్లు నమోదైంది."),
    "answer_balance": ("Your balance is {amount}.", "आपके हिसाब से {amount} बाकी हैं।", "మీ లెక్క ప్రకారం {amount} రావాలి."),
    "answer_accepted": ("Of the accepted work, {amount} remains unpaid.", "मंजूर काम में {amount} का भुगतान बाकी है।", "అంగీకరించిన పనికి ఇంకా {amount} రావాలి."),
    "answer_deductions": ("Reported deduction: {amount}. Agreed deduction: {agreed}.", "बताई गई कटौती {amount}। मानी गई कटौती {agreed}।", "చెప్పిన కోత {amount}. ఒప్పుకున్న కోత {agreed}."),
    "answer_no_deduction": ("No deduction has been reported.", "कोई कटौती दर्ज नहीं है।", "కోత నమోదు కాలేదు."),
    "payment_date_confirm": ("Set the expected payment date to {date}?", "भुगतान की तय तारीख {date} दर्ज करें?", "డబ్బులు రావాల్సిన తేదీ {date}గా నమోదు చేయాలా?"),
    "payment_date_clear": ("Clear the expected payment date?", "भुगतान की तारीख हटाएँ?", "చెల్లింపు తేదీ తీసివేయాలా?"),
    "reminder_due_today": ("Card {card}: expected today, {amount} in your records.", "पर्ची {card}: आपके हिसाब से {amount} आज मिलने हैं।", "చీటీ {card}: మీ లెక్క ప్రకారం {amount} ఈరోజు రావాలి."),
    "reminder_name": ("Contractor: {name}.", "ठेकेदार: {name}।", "కాంట్రాక్టర్: {name}."),
    "reminder_recorded": ("These amounts are from your records.", "ये रकम आपके दर्ज हिसाब से हैं।", "ఈ మొత్తాలు మీరు నమోదు చేసిన లెక్క ప్రకారం."),
    "details_saved": ("Payment details saved.", "भुगतान की जानकारी दर्ज हुई।", "చెల్లింపు వివరాలు నమోదయ్యాయి."),
    "payment_date_retry": ("Open a saved job as the worker, then say the payment date.", "अपनी काम की पर्ची खोलकर भुगतान की तारीख बताइए।", "మీ పని చీటీ తెరిచి చెల్లింపు తేదీ చెప్పండి."),
    "aggregate": ("Your saved cards with a recorded balance total {amount} outstanding.", "दर्ज बाकी रकम वाली पर्चियों का कुल बकाया {amount} है।", "బాకీ నమోదైన చీటీలలో మొత్తం {amount} రావాలి."),
    "excluded": ("Cards with incomplete information: {count}.", "अधूरी जानकारी वाली पर्चियाँ: {count}।", "వివరాలు పూర్తికాని చీటీలు: {count}."),
    "no_known": ("No matching balances are recorded.", "इस सवाल के लिए कोई बकाया दर्ज नहीं है।", "ఈ ప్రశ్నకు సంబంధించిన బాకీ నమోదు కాలేదు."),
    "ranking": ("Highest recorded balance: {name}, {amount}.", "सबसे ज़्यादा दर्ज बकाया: {name}, {amount}।", "నమోదైన బాకీ ఎక్కువగా ఉన్నది: {name}, {amount}."),
    "reminders_empty": ("No open payment reminders with a recorded balance.", "दर्ज बकाया के लिए कोई खुला भुगतान रिमाइंडर नहीं है।", "నమోదైన బాకీకి చెల్లింపు గుర్తులు లేవు."),
    "reminder_overdue": ("Card {card}: {amount} was due on {date}.", "पर्ची {card}: {amount} की तारीख {date} बीत गई।", "చీటీ {card}: {amount} చెల్లించాల్సిన తేదీ {date} దాటింది."),
    "reminder_upcoming": ("Card {card}: {amount} is due on {date}.", "पर्ची {card}: {amount} की तारीख {date} है।", "చీటీ {card}: {amount} చెల్లించాల్సిన తేదీ {date}."),
    "saved_missing": ("Say the number of a saved job card.", "सहेजी गई काम की पर्ची का नंबर बताइए।", "సేవ్ చేసిన పని చీటీ సంఖ్య చెప్పండి."),
    "welcome": ("Say the number of pieces and the rate for a new job.", "नए काम के लिए पीस और प्रति पीस की दर बताइए।", "కొత్త పని కోసం పీసుల సంఖ్య, పీసు ధర చెప్పండి."),
    "quantity": ("How many pieces were assigned?", "काम के कितने पीस मिले?", "పని కోసం ఎన్ని పీసులు ఇచ్చారు?"),
    "rate": ("How much per piece?", "एक पीस का कितना?", "ఒక్కో పీసుకు ఎంత?"),
    "due": ("When is it due? Say a day or say skip.", "काम कब देना है? दिन बताइए या छोड़िए कहें।", "పని ఎప్పుడు ఇవ్వాలి? రోజు చెప్పండి లేదా వదిలేయండి అనండి."),
    "description": ("Say a short work description or say skip.", "काम का नाम बोलिए या छोड़िए कहें।", "పని పేరు చెప్పండి లేదా వదిలేయండి అనండి."),
    "contractor_name": ("Say just the contractor’s name, or say skip.", "सिर्फ़ ठेकेदार का नाम बोलिए, या छोड़िए कहें।", "కాంట్రాక్టర్ పేరు మాత్రమే చెప్పండి లేదా వదిలేయండి అనండి."),
    "delivered": ("How many pieces did you hand over?", "आपने कितने पीस सौंपे?", "పూర్తి చేసి అప్పగించిన పీసులు ఎన్ని?"),
    "accepted": ("How many pieces were accepted?", "कितने पीस मंजूर हुए?", "ఎన్ని పీసులు అంగీకరించారు?"),
    "pending": ("How many pieces are pending? Say zero if none or say skip if unknown.", "कितने पीस बाकी हैं? कोई नहीं तो शून्य, पता नहीं तो कहिए छोड़ें।", "ఇంకా తేలని పీసులు ఎన్ని? ఏవీ లేకపోతే సున్నా అనండి. తెలియకపోతే వదిలేయండి అనండి."),
    "remaining": ("What about the other {count} pieces? How many are still pending?", "बाकी {count} पीस में से कितने अभी बाकी हैं?", "మిగిలిన {count} పీసుల్లో ఇంకా తేలనివి ఎన్ని?"),
    "disputed": ("How many pieces are disputed?", "कितने पीस पर विवाद है?", "ఎన్ని పీసులు వివాదంలో ఉన్నాయి?"),
    "deduction": ("What deduction was reported? Say zero if there was none, or skip if unknown.", "कितनी कटौती बताई गई? नहीं हुई तो शून्य, पता नहीं तो छोड़ें।", "ఎంత కోత చెప్పారు? కోత లేకపోతే సున్నా, తెలియకపోతే వదిలేయండి అనండి."),
    "payment": ("How much did you actually receive?", "आपको वास्तव में कितने रुपये मिले?", "మీకు నిజంగా ఎంత డబ్బు అందింది?"),
    "payment_recorded": ("Payment of {amount} recorded.", "{amount} का भुगतान दर्ज किया।", "{amount} చెల్లింపు నమోదు చేశాను."),
    "payment_corrected": ("Payment corrected to {amount}.", "भुगतान सुधारकर {amount} दर्ज किया।", "చెల్లింపును {amount}కు సరిచేశాను."),
    "payment_work": ("Your total work value is {amount}.", "आपके पूरे किए गए काम की कीमत {amount} है।", "మీ పని విలువ {amount}."),
    "payment_progress": ("You have received {received}, and {balance} is still outstanding according to your work record.", "आपको {received} मिले हैं। आपके काम के हिसाब से {balance} बाकी हैं।", "మీకు {received} అందాయి. మీ పని లెక్క ప్రకారం ఇంకా {balance} రావాలి."),
    "worker_excess": ("Received above the completed work balance: {amount}.", "पूरे किए गए काम के हिसाब से {amount} ज़्यादा मिले।", "పూర్తి చేసిన పని లెక్క కంటే {amount} ఎక్కువగా అందాయి."),
    "review": ("Do you agree with the deduction or dispute it?", "क्या आप कटौती से सहमत हैं या यह गलत है?", "కోతకు ఒప్పుకుంటున్నారా లేదా అది తప్పా?"),
    "ready": ("Say what you want to record, or ask for the settlement.", "जो दर्ज करना है वह बताइए, या हिसाब पूछिए।", "ఏది నమోదు చేయాలో చెప్పండి. లెక్క వినాలంటే లెక్క వివరించండి అని అడగండి."),
    "repeat": ("I couldn’t hear that clearly. {prompt}", "साफ़ सुनाई नहीं दिया। {prompt}", "స్పష్టంగా వినిపించలేదు. {prompt}"),
    "repeat_count": ("I didn’t hear a count. Say the number followed by ‘pieces’, for example ‘ten pieces’. {prompt}", "गिनती सुनाई नहीं दी। संख्या के साथ ‘पीस’ बोलिए, जैसे ‘दस पीस’। {prompt}", "పీసుల సంఖ్య వినిపించలేదు. సంఖ్యతో పాటు ‘పీసులు’ అని చెప్పండి. ఉదాహరణకు ‘పది పీసులు’. {prompt}"),
    "limit": ("Say a smaller whole number. {prompt}", "छोटी पूरी संख्या बताइए। {prompt}", "చిన్న పూర్ణ సంఖ్య చెప్పండి. {prompt}"),
    "switch": ("{role}. {prompt}", "{role}। {prompt}", "{role}. {prompt}"),
    "finish": ("Please confirm or cancel the current entry first.", "पहले इस बात की पुष्टि करें या दर्ज करना रद्द करें।", "ముందు ఈ నమోదును నిర్ధారించండి లేదా రద్దు చేయండి."),
    "confirm_retry": ("Please say yes or no again, or repeat the field you want to correct.", "फिर से हाँ जी या नहीं कहिए, या जो बदलना है वह बताइए।", "మళ్లీ అవును లేదా కాదు అనండి, లేదా ఏ వివరాన్ని మార్చాలో చెప్పండి."),
    "worker_only": ("Switch to the worker’s account for that entry.", "यह दर्ज करने के लिए कामगार की तरफ जाएँ।", "దాన్ని నమోదు చేయడానికి పనివారి లెక్కకు మారండి."),
    "other_only": ("Choose the contractor or register account first.", "पहले ठेकेदार या उसके रजिस्टर की तरफ जाएँ।", "ముందు కాంట్రాక్టర్ లేదా రిజిస్టర్ లెక్కను ఎంచుకోండి."),
    "same_role": ("Switch to the original reporting role to correct this account.", "सुधार के लिए उसी तरफ जाएँ जहाँ से यह दर्ज हुआ था।", "సరిచేయడానికి మొదట నమోదు చేసిన వైపుకు మారండి."),
    "missing_deduction": ("There is no reported deduction to review yet.", "अभी समीक्षा के लिए कोई कटौती दर्ज नहीं है।", "సమీక్షించడానికి ఇంకా కోత నమోదు కాలేదు."),
    "cancelled": ("Draft cancelled. The record is unchanged.", "मसौदा रद्द हुआ। हिसाब पहले जैसा है।", "ముసాయిదా రద్దయింది. లెక్క మారలేదు."),
    "saved": ("Saved. You can ask what is still open.", "दर्ज हो गया। पूछिए, क्या बाकी है?", "నమోదైంది. ఇంకా ఏమి తేలాల్సి ఉందో అడగవచ్చు."),
    "card_saved": ("Job card #{number} saved", "काम की पर्ची #{number} दर्ज हो गई", "పని చీటీ #{number} సేవ్ అయింది"),
    "missing_work": ("Work assignment or handover is still missing.", "काम का विवरण या सौंपे गए पीस अभी दर्ज नहीं हैं।", "పని వివరాలు లేదా అప్పగించిన పీసులు ఇంకా నమోదు కాలేదు."),
    "missing_other": ("The contractor’s accepted count is missing.", "ठेकेदार की तरफ से मंजूर पीस की संख्या दर्ज नहीं है।", "కాంట్రాక్టర్ అంగీకరించిన పీసుల సంఖ్య ఇంకా నమోదు కాలేదు."),
    "count_assignment": ("The job card says {recorded} pieces. The contractor reported {reported} pieces. Check how many pieces the worker actually handed over.", "काम की पर्ची में {recorded} पीस हैं। ठेकेदार के हिसाब में {reported} पीस हैं। जाँचें कि कामगार ने कितने पीस सौंपे।", "పని చీటీలో {recorded} పీసులు ఉన్నాయి. కాంట్రాక్టర్ లెక్కలో {reported} పీసులు ఉన్నాయి. పనివారు ఎన్ని పీసులు అప్పగించారో చూసుకోండి."),
    "count_handover": ("The worker recorded handing over {recorded} pieces. The contractor reported {reported} pieces. Please check both counts.", "कामगार ने {recorded} पीस सौंपने की बात दर्ज की है। ठेकेदार के हिसाब में {reported} पीस हैं। दोनों गिनतियाँ जाँचें।", "పనివారు అప్పగించినవి {recorded} పీసులు. కాంట్రాక్టర్ లెక్కలో {reported} పీసులు ఉన్నాయి. రెండు లెక్కలు చూసుకోండి."),
    "completed_value": ("Completed work value", "किए गए काम की कीमत", "చేసిన పని విలువ"),
    "accepted_value": ("Accepted work value", "स्वीकृत काम की कीमत", "అంగీకరించిన పని విలువ"),
    "piece_difference": ("Handed over minus accepted: {count} pieces.", "सौंपे गए और मंजूर पीस का अंतर: {count}।", "అప్పగించిన పీసులు, అంగీకరించిన పీసుల మధ్య తేడా: {count}."),
    "work_difference": ("Difference in work value (completed minus accepted)", "काम की कीमत में अंतर (किए गए काम में से स्वीकृत काम घटाकर)", "పని విలువలో తేడా"),
    "completed_balance": ("Still to receive according to your record", "आपके हिसाब से अभी मिलने बाकी", "మీ లెక్క ప్రకారం ఇంకా రావాల్సిన డబ్బు"),
    "balance_difference": ("Difference between the two remaining balances", "दोनों बाकी रक़मों में अंतर", "ఇంకా రావాల్సిన రెండు మొత్తాల మధ్య తేడా"),
    "unclassified_value": ("Work value with no reported status", "बिना दर्ज स्थिति वाले काम की कीमत", "స్థితి నమోదు కాని పని విలువ"),
    "accepted_balance": ("Still to receive for work the contractor accepted", "ठेकेदार ने जो काम मंजूर किया, उसका बाकी भुगतान", "కాంట్రాక్టర్ అంగీకరించిన పనికి ఇంకా రావాల్సిన డబ్బు"),
    "accepted_deductions": ("Agreed deductions", "सहमति वाली कटौती", "అంగీకరించిన కోతలు"),
    "accepted_excess": ("Amount received above current accepted payable", "अभी स्वीकृत देय रकम से अधिक मिला", "ప్రస్తుతం అంగీకరించిన లెక్క కంటే ఎక్కువగా అందిన డబ్బు"),
    "count_short": ("{count} handed-over pieces have no status in that account.", "सौंपे गए {count} पीस की स्थिति उस हिसाब में दर्ज नहीं है।", "అప్పగించిన {count} పీసుల స్థితి ఆ లెక్కలో నమోదు కాలేదు."),
    "count_over": ("That account lists {count} more pieces than the worker recorded handing over.", "उस हिसाब में कामगार की सौंपी गई गिनती से {count} पीस ज़्यादा हैं।", "ఆ లెక్కలో పనివారు అప్పగించిన సంఖ్య కంటే {count} పీసులు ఎక్కువగా ఉన్నాయి."),
    "unclassified": ("{count} pieces still need a status.", "{count} पीस की स्थिति अभी साफ़ नहीं है।", "{count} పీసుల స్థితి ఇంకా తెలియదు."),
    "unknown_deduction": ("The contractor’s deduction amount is unknown.", "ठेकेदार की कटौती की रकम अभी पता नहीं है।", "కాంట్రాక్టర్ కోత మొత్తం ఇంకా తెలియదు."),
    "payment_unknown": ("No receipt has been confirmed.", "रकम मिलने की पुष्टि अभी नहीं हुई।", "డబ్బు అందిందని ఇంకా నిర్ధారించలేదు."),
    "payment_total": ("You confirmed receiving {amount}.", "आपने {amount} मिलने की पुष्टि की।", "మీకు {amount} అందాయని నిర్ధారించారు."),
    "expected": ("Expected if all pieces are accepted: {amount}.", "सारे पीस मंजूर हों तो {amount}।", "అన్ని పీసులు అంగీకరిస్తే {amount}."),
    "contractor_net": ("The contractor’s account comes to {amount}.", "ठेकेदार के हिसाब में {amount} हैं।", "కాంట్రాక్టర్ లెక్క ప్రకారం {amount}."),
    "ask_confirm": ("Save this? Say yes or no.", "दर्ज कर दूँ? हाँ जी, या नहीं कहिए।", "నమోదు చేయనా? అవును లేదా కాదు అని చెప్పండి."),
    "ask_confirm_report": ("Say yes to save this as the reported count, or say no to discard it and check the numbers.", "यह बताई गई गिनती दर्ज करने के लिए हाँ कहिए। फिर से जाँचने के लिए नहीं कहिए।", "చెప్పిన లెక్కను నమోదు చేయాలంటే అవును అనండి. మళ్లీ చూసుకోవాలంటే కాదు అనండి."),
    "whole_only": ("Please give a non-negative whole amount or count. Nothing was saved.", "पूरी संख्या बताइए। कोई ऋणात्मक संख्या नहीं। कुछ दर्ज नहीं हुआ।", "రుణ సంఖ్య లేకుండా పూర్ణ సంఖ్య చెప్పండి. ఏదీ నమోదు కాలేదు."),
    "amend": ("Change {old} to {new}.", "पहले {old}, अब {new}।", "ముందు {old}, ఇప్పుడు {new}."),
}

LABELS = {
    "worker": ("Worker account", "कामगार की तरफ", "పనివారి లెక్క"),
    "contractor": ("Spoken in contractor mode", "ठेकेदार की तरफ से बोला गया", "కాంట్రాక్టర్ వైపు చెప్పినది"),
    "register": ("Reported by the worker from the register", "कामगार ने रजिस्टर से बताया", "పనివారు రిజిస్టర్ నుంచి చెప్పినది"),
    "quantity": ("assigned", "काम के पीस", "పని పీసులు"), "rate": ("per piece", "प्रति पीस", "పీసుకు"),
    "due": ("due date", "देने की तारीख", "ఇవ్వాల్సిన తేదీ"), "description": ("work", "काम", "పని"),
    "contractor_name": ("contractor name", "ठेकेदार का नाम", "కాంట్రాక్టర్ పేరు"),
    "delivered": ("handed over", "सौंपे गए पीस", "పూర్తి చేసిన పీసులు"), "accepted": ("accepted", "मंजूर पीस", "అంగీకరించిన పీసులు"),
    "pending": ("pending pieces", "बाकी पीस", "ఇంకా తేలని పీసులు"), "disputed": ("disputed pieces", "विवाद वाले पीस", "వివాదంలో ఉన్న పీసులు"),
    "deduction": ("reported deduction", "बताई गई कटौती", "చెప్పిన కోత"), "payment": ("payment received", "मिली रकम", "అందిన డబ్బు"),
    "open": ("awaiting review", "जाँच बाकी", "ఇంకా పరిశీలించాలి"), "agreed": ("agreed", "सहमति दर्ज", "అంగీకారం నమోదు"),
    "disputed_status": ("disputed", "असहमति दर्ज", "అసమ్మతి నమోదు"),
}
REQUIRED = {"job": ("quantity", "rate"), "handover": ("delivered",), "assessment": ("accepted", "pending"),
            "deduction": ("deduction",), "payment": ("payment",), "review": ("review",)}
CONTRACTOR_MODES = {"assessment", "deduction"}
LABELS.update({
    "completed": ("completed pieces", "पूरे किए पीस", "పూర్తి చేసిన పీసులు"),
    "reason": ("reason", "कारण", "కారణం"),
    "no_payment": ("no payment received yet", "अभी कोई भुगतान नहीं मिला", "ఇంకా చెల్లింపు అందలేదు"),
    "unknown_acceptance": ("acceptance is unknown", "मंज़ूरी की गिनती पता नहीं है", "అంగీకరించిన పీసుల లెక్క తెలియదు"),
})
PIECE_FIELDS = {"completed", "quantity", "delivered", "accepted", "pending", "disputed"}


def phrase(key, lang, **values):
    return (COPY[key] if key in COPY else LABELS[key])[("en", "hi", "te").index(lang)].format(**values)


def strings(render, **extra):
    return {"en": render("en"), "hi": render("hi"), "te": render("te"), **extra}


def label(key, lang):
    return LABELS[key][("en", "hi", "te").index(lang)]


def prompt(key, **values):
    return strings(lambda lang: phrase(key, lang, **values))


def retry_prompt(key, draft):
    readback = draft.get("readback")
    if not readback:
        return prompt(key)
    return strings(lambda lang: f"{phrase(key, lang)} {readback[lang]}")


def guided_count(role, summary):
    if role == "worker":
        if not summary["terms"]:
            return "job", "quantity"
        if summary["handover"] is None:
            return "handover", "delivered"
    elif summary["handover"] is not None and summary["accepted"] is None:
        return "assessment", "accepted"
    return None


def field_text(key, value, lang):
    if key == "due" and lang != "en":
        return spoken_date(value, lang)
    if key in {"rate", "deduction", "payment"}:
        return f"₹{value:,}" if lang == "en" else money(value * 100, lang)
    if isinstance(value, int):
        return str(value) if lang == "en" else number(value, lang)
    return value


def count_warning(check, lang):
    return phrase(f'count_{check["basis"]}', lang,
                  recorded=field_text("quantity", check["recorded"], lang),
                  reported=field_text("quantity", check["reported"], lang))


def _total_money(paise, lang):
    rupees, coins = divmod(paise, 100)
    if lang == "en":
        return f"₹{rupees:,}" + (f".{coins:02d}" if coins else "")
    if rupees > MAX_RUPEES:
        whole = f'{rupees} ' + ("रुपये" if lang == "hi" else "రూపాయలు")
    else:
        whole = money(rupees * 100, lang)
    return whole + (f' {number(coins, lang)} ' + ("पैसे" if lang == "hi" else "పైసలు") if coins else "")


def focused_reply(summary, topic):
    p = summary["payment_summary"]

    def render(lang):
        def cash(value):
            return _total_money(value, lang)
        if topic == "received":
            if summary["received_paise"] is None:
                return phrase("payment_unknown", lang)
            return phrase("answer_received", lang, amount=cash(p["received"]))
        if topic == "deduction":
            if summary["deduction_paise"] is None:
                return phrase("answer_no_deduction", lang)
            return phrase("answer_deductions", lang, amount=cash(summary["deduction_paise"]), agreed=cash(p["deductions"]))
        parts = [phrase("missing_work", lang) if p["completed_balance"] is None else
                 phrase("answer_balance", lang, amount=cash(p["completed_balance"]))]
        if p["balance"] is not None:
            parts.append(phrase("answer_accepted", lang, amount=cash(p["balance"])))
        else:
            parts.append(phrase("missing_other", lang))
        if p["excess"]:
            parts.append(f'{phrase("accepted_excess", lang)}: {cash(p["excess"])}.')
        if p["worker_excess"]:
            parts.append(phrase("worker_excess", lang, amount=cash(p["worker_excess"])))
        return " ".join(parts)

    return strings(render)


def payment_reply(summary, event):
    p = summary["payment_summary"]

    def render(lang):
        cash = lambda paise: _total_money(paise, lang)
        parts = [phrase("payment_corrected" if event.replaces else "payment_recorded", lang,
                        amount=cash(event.data["payment_paise"]))]
        if p["completed"] is None:
            parts += [phrase("answer_received", lang, amount=cash(p["received"])), phrase("missing_work", lang)]
        else:
            parts += [phrase("payment_work", lang, amount=cash(p["completed"])),
                      phrase("payment_progress", lang, received=cash(p["received"]), balance=cash(p["completed_balance"]))]
        if p["balance"] is not None:
            parts.append(phrase("answer_accepted", lang, amount=cash(p["balance"])))
        if p["worker_excess"]:
            parts.append(phrase("worker_excess", lang, amount=cash(p["worker_excess"])))
        if p["excess"]:
            parts.append(f'{phrase("accepted_excess", lang)}: {cash(p["excess"])}.')
        return " ".join(parts)

    return strings(render)


def aggregate_reply(total, known, excluded):
    return strings(lambda lang: (phrase("aggregate", lang, amount=_total_money(total, lang))
                   if known else phrase("no_known", lang)) +
                   (" " + phrase("excluded", lang, count=excluded) if excluded else ""))


def saved_receipts_reply(receipts, excluded):
    return strings(lambda lang: (phrase("saved_receipts", lang, amount=_total_money(sum(receipts), lang))
                   if receipts else phrase("payment_unknown", lang)) +
                   (" " + phrase("excluded", lang, count=excluded) if excluded else ""))


def ranking_reply(totals, excluded):
    if not totals:
        return aggregate_reply(0, 0, excluded)
    highest = max(totals.values())
    names = ", ".join(sorted(name for name, value in totals.items() if value == highest))
    return strings(lambda lang: phrase("ranking", lang, name=names, amount=_total_money(highest, lang)) +
                   (" " + phrase("excluded", lang, count=excluded) if excluded else ""))


def payment_date_reply(due):
    if not due:
        return prompt("payment_date_clear")
    return strings(lambda lang: phrase("payment_date_confirm", lang,
                   date=due if lang == "en" else spoken_date(due, lang)))


def reminders_reply(reminders):
    if not reminders:
        return prompt("reminders_empty")
    return strings(lambda lang: phrase("reminder_recorded", lang) + " " + " ".join(
        (phrase("reminder_name", lang, name=batch["contractor_name"]) + " " if batch["contractor_name"] else "") +
        phrase("reminder_" + item["status"], lang, card=batch["number"], amount=_total_money(item["balance"], lang),
               date=batch["payment_due"] if lang == "en" else spoken_date(batch["payment_due"], lang)) +
        (" " + phrase("answer_accepted", lang, amount=_total_money(item["accepted_balance"], lang))
         if item.get("accepted_balance") is not None else "") +
        (" " + label("disputed", lang) + ": " + _total_money(item["disputed_work"], lang) + "."
         if item.get("disputed_work") else "") +
        (" " + label("deduction", lang) + ": " + _total_money(item["disputed_deduction"], lang) +
         ". " + phrase("disputed_status", lang) + "." if item.get("disputed_deduction") else "")
        for batch, item in reminders))


def summary_reply(summary, destination=None):
    def render(lang):
        def qty(value):
            return field_text("quantity", value, lang)

        def cash(paise):
            rupees, coins = divmod(abs(paise), 100)
            if lang == "en":
                amount = f"₹{rupees:,}" + (f".{coins:02d}" if coins else "")
            else:
                amount = money(rupees * 100, lang)
                if coins:
                    amount += f' {number(coins, lang)} ' + ("पैसे" if lang == "hi" else "పైసలు")
            if paise >= 0:
                return amount
            return {"en": "minus ", "hi": "ऋण ", "te": "మైనస్ "}[lang] + amount

        parts = []
        if payment := summary.get("payment_summary"):
            for key, copy in (("completed", "completed_value"), ("accepted", "accepted_value"),
                              ("completed_balance", "completed_balance"), ("balance", "accepted_balance"),
                              ("work_difference", "work_difference"), ("deductions", "accepted_deductions"),
                              ("excess", "accepted_excess")):
                if payment[key] is not None and (key not in {"excess", "deductions"} or payment[key]):
                    parts.append(f'{phrase(copy, lang)}: {cash(payment[key])}.')
            if pieces := payment["piece_difference"]:
                spoken_count = qty(abs(pieces))
                if pieces < 0:
                    spoken_count = {"en": "minus ", "hi": "ऋण ", "te": "మైనస్ "}[lang] + spoken_count
                parts.append(phrase("piece_difference", lang, count=spoken_count))
            if payment["balance_difference"] is not None and payment["balance_difference"] != payment["work_difference"]:
                parts.append(f'{phrase("balance_difference", lang)}: {cash(payment["balance_difference"])}.')
        if summary["completed"] is not None and summary["completed"] != summary["handover"]:
            parts.append(f'{label("completed", lang)}: {qty(summary["completed"])}.')
        if summary["handover"] is None:
            parts.append(phrase("missing_work", lang))
        else:
            parts.append(f'{label("delivered", lang)}: {qty(summary["handover"])}.')
        if summary["accepted"] is None:
            parts.append(phrase("missing_other", lang))
        else:
            parts.append(f'{label("accepted", lang)}: {qty(summary["accepted"])}.')
        for key in ("pending", "disputed"):
            if summary[key] is not None and summary[f"{key}_paise"] is not None:
                parts.append(f'{label(key, lang)}: {qty(summary[key])}, {cash(summary[f"{key}_paise"])}.')
        if payment and payment["worker_excess"]:
            parts.append(phrase("worker_excess", lang, amount=cash(payment["worker_excess"])))
        if check := summary["count_check"]:
            parts.append(count_warning(check, lang))
            if check["basis"] == "handover":
                excess = check["reported"] - check["recorded"]
                parts.append(phrase("count_over", lang, count=qty(excess)))
        elif summary["unclassified"]:
            parts.append(phrase("count_short", lang, count=qty(summary["unclassified"])))
            if payment and payment["unclassified_value"] is not None:
                parts.append(f'{phrase("unclassified_value", lang)}: {cash(payment["unclassified_value"])}.')
        if summary["handover"] is None and summary["expected_paise"] is not None:
            parts.append(phrase("expected", lang, amount=cash(summary["expected_paise"])))
        if summary["deduction_paise"] is not None:
            status = summary["deduction_status"]
            status = "disputed_status" if status == "disputed" else status
            parts.append(f'{label("deduction", lang)}: {cash(summary["deduction_paise"])}. {phrase(status, lang)}.')
        elif summary["accepted"] is not None:
            parts.append(phrase("unknown_deduction", lang))
        if not payment and summary["contractor_net_paise"] is not None:
            parts.append(phrase("contractor_net", lang, amount=cash(summary["contractor_net_paise"])))
        if summary["received_paise"] is None:
            parts.append(label("no_payment", lang) + "." if any(
                event["kind"] == "payment_check" for event in summary["events"]) else phrase("payment_unknown", lang))
        else:
            parts.append(phrase("payment_total", lang, amount=cash(summary["received_paise"])))
        return " ".join(parts)

    return strings(render, destination=destination)


def discrepancy_reply(summary, *, worker_balance=False):
    reply = summary_reply(summary)
    p = summary["payment_summary"]
    if p["completed"] is None or p["accepted"] is None:
        return reply

    def cash(paise):
        rupees, coins = divmod(paise, 100)
        return f"{rupees:,}" + (f".{coins:02d}" if coins else "") + (" rupee" if paise == 100 else " rupees")

    parts = [
        f'You completed {summary["completed"]} pieces worth {cash(p["completed"])}.',
        f'Your contractor accepted {summary["accepted"]} pieces worth {cash(p["accepted"])}.',
    ]
    if summary["completed"] != summary["handover"]:
        parts.append(f'You handed over {summary["handover"]} of those pieces.')
    if check := summary["count_check"]:
        parts.append(count_warning(check, "en"))
    else:
        if summary["pending"] and p["pending"] is not None:
            prefix = "The remaining" if summary["pending"] == p["piece_difference"] and summary["completed"] == summary["handover"] else "Another"
            parts.append(f'{prefix} {summary["pending"]} pieces, worth {cash(p["pending"])}, are still pending acceptance.')
        if summary["disputed"] and p["disputed_work"] is not None:
            parts.append(f'{summary["disputed"]} pieces worth {cash(p["disputed_work"])} are disputed.')
        if summary["unclassified"]:
            parts.append(f'{summary["unclassified"]} pieces still need a status.')
    if p["deductions"]:
        parts.append(f'Agreed deductions total {cash(p["deductions"])}.')
    if summary["received_paise"] is None:
        parts.append(f'No payments have been recorded. {cash(p["balance"])} is outstanding for accepted work.')
    else:
        parts.append(f'You have received {cash(p["received"])}, so {cash(p["balance"])} is outstanding for accepted work.')
    if worker_balance and p["completed_balance"] != p["balance"]:
        parts.append(f'Your work record shows {cash(p["completed_balance"])} still outstanding.')
    if p["worker_excess"]:
        parts.append(phrase("worker_excess", "en", amount=cash(p["worker_excess"])))
    if p["excess"]:
        parts.append(f'You received {cash(p["excess"])} above the accepted work balance.')
    return {**reply, "en": " ".join(parts)}


def _existing(summary, kind):
    return next((e for e in reversed(tuple(current_events(summary["events"]).values())) if e["kind"] == kind), None)


def _state(mode, role, fields, *, new_batch=False, correction=False):
    return {"mode": mode, "role": role, "fields": fields, "new_batch": new_batch, "correction": correction}


def begin(command, dialog, summary):
    role = dialog.get("role", "worker")
    if command == "cancel":
        return {"role": role}, prompt("cancelled")
    if dialog.get("mode"):
        return dialog, retry_prompt("finish", dialog)
    if command == "summary" or command == "slip":
        return dialog, summary_reply(summary, "slip" if command == "slip" and summary["terms"] else None)
    if command in LABELS and command in {"worker", "contractor", "register"}:
        next_prompt = "ready"
        if summary["terms"]:
            if command == "worker" and summary["handover"] is None:
                next_prompt = "delivered"
            elif command in {"contractor", "register"} and summary["accepted"] is None:
                next_prompt = "accepted"
        return {"role": command}, strings(lambda lang: phrase("switch", lang, role=phrase(command, lang), prompt=phrase(next_prompt, lang)))
    if command not in REQUIRED and command != "new":
        return dialog, prompt("ready")
    if command == "new":
        role = "worker"
    new = command == "new" or not summary["terms"]
    mode = "job" if command == "new" else command
    if mode != "job" and new:
        return dialog, prompt("welcome")
    if mode not in CONTRACTOR_MODES and role != "worker":
        return dialog, prompt("worker_only")
    if mode in CONTRACTOR_MODES and role == "worker":
        return dialog, prompt("other_only")
    if mode == "review" and not _existing(summary, "deduction"):
        return dialog, prompt("missing_deduction")
    return _ask(_state(mode, role, {}, new_batch=new), REQUIRED[mode][0], summary)


def voice_back(draft, summary):
    mode = draft.get("mode")
    if mode == "job" and not draft.get("draft_correction") and not draft.get("resume_after_saved"):
        fields = draft["fields"]
        order = ("quantity", "rate", "due", "description")
        order = ("contractor_name", *order) if draft.get("contractor_id") else (*order, "contractor_name")
        previous = next((key for key in reversed(order) if key in fields), None)
        if previous:
            revised = {key: value for key, value in draft.items() if key not in {"proposal_id", "changes", "readback"}}
            return _ask({**revised, "fields": {key: value for key, value in fields.items() if key != previous}}, previous, summary)
    return draft, retry_prompt("voice_no_back", draft) if mode else prompt("voice_menu")


def edit_job_field(draft, field, summary):
    fields = {key: value for key, value in draft["fields"].items() if key != field}
    pending = {"proposal_id", "changes", "readback"}
    revised = {key: value for key, value in draft.items() if key not in pending}
    return _ask({**revised, "fields": fields, "editing_job_field": True}, field, summary)


def _ask(draft, key, summary):
    draft = {**draft, "ask": key}
    if key == "pending" and draft.get("correction") and summary["handover"] is not None:
        fields = draft["fields"]
        remaining = summary["handover"] - fields.get("accepted", 0) - (fields.get("disputed") or 0)
        if 0 < remaining <= MAX_RUPEES:
            return draft, strings(lambda lang: phrase("remaining", lang, count=field_text("quantity", remaining, lang)))
    return draft, prompt(key)


def _changes(draft, summary):
    f, mode, role = draft["fields"], draft["mode"], draft["role"]
    result = []

    def add(kind, data, replace=True):
        if not draft["new_batch"] and replace:
            old = _existing(summary, kind)
        else:
            old = None
        if old and old["data"] == data and old["role"] == role:
            return
        result.append(Change(kind, role, data, old["id"] if old else None))

    if mode == "job":
        add("job", {"quantity": f["quantity"], "rate_paise": f["rate"] * 100,
                    "due": f.get("due"), "description": f.get("description")})
        if draft["new_batch"] and draft.get("completed_work"):
            add("handover", {"delivered": f["quantity"]})
    elif mode == "handover":
        handover = {"delivered": f["delivered"]}
        if "completed" in f:
            handover["completed"] = f["completed"]
        elif (previous := _existing(summary, "handover")) and "completed" in previous["data"]:
            handover["completed"] = max(f["delivered"], previous["data"]["completed"])
        add(mode, handover)
    elif mode == "assessment":
        add(mode, {key: f.get(key) for key in ("accepted", "pending", "disputed")})
        if f.get("deduction") is not None:
            add("deduction", {"deduction_paise": f["deduction"] * 100})
    elif mode == "deduction" and f["deduction"] is not None:
        payload = {"deduction_paise": f["deduction"] * 100}
        if "deduction_decision" in f:
            payload.update(reason=f.get("reason"), deduction_decision=f["deduction_decision"])
        add(mode, payload)
    elif mode == "payment":
        if draft.get("lifecycle") and f["payment"] == 0:
            add("payment_check", {})
        else:
            add(mode, {"payment_paise": f["payment"] * 100}, draft["correction"])
    elif mode == "review":
        add(mode, {"status": f["review"], "deduction_id": _existing(summary, "deduction")["id"]})
    return result


def _proposal(draft, summary, method):
    changes = _changes(draft, summary)
    if not changes:
        return {"role": draft["role"]}, prompt("ready")
    assessment = next((event.data for event in changes if event.kind == "assessment"), {})
    check = count_check(summary["terms"].get("quantity"), summary["handover"], assessment)

    def render(lang):
        facts = []
        keys = {"rate_paise": "rate", "deduction_paise": "deduction", "payment_paise": "payment"}
        for event in changes:
            if event.kind == "payment_check":
                facts.append(label("no_payment", lang))
            if event.kind == "assessment" and event.data["accepted"] is None:
                facts.append(label("unknown_acceptance", lang))
            old = next((item["data"] for item in summary["events"] if item["id"] == event.replaces), {})
            for key, value in event.data.items():
                if value is None or key == "deduction_id":
                    continue
                if key in {"status", "deduction_decision"}:
                    facts.append(phrase("disputed_status" if value == "disputed" else value, lang))
                    continue
                field = keys.get(key, key)
                display = field_text(field, value // 100 if key in keys else value, lang)
                previous = old.get(key)
                if previous is not None and previous != value:
                    previous = field_text(field, previous // 100 if key in keys else previous, lang)
                    display = phrase("amend", lang, old=previous, new=display).rstrip(".।")
                facts.append(f"{label(field, lang)}: {display}")
        if draft["mode"] == "job":
            if name := draft.get("contractor_label") or draft["fields"].get("contractor_name"):
                facts.append(f'{label("contractor_name", lang)}: {name}')
            total = draft["fields"]["quantity"] * draft["fields"]["rate"] * 100
            facts.append(phrase("voice_job_value", lang) + ": " + _total_money(total, lang))
        readback = ". ".join([phrase(draft["role"], lang), *facts])
        if context := draft.get("card_context"):
            readback = f"{context[lang]} {readback}"
        if check:
            return f'{readback}. {count_warning(check, lang)} {phrase("ask_confirm_report", lang)}'
        return f'{readback}. {phrase("ask_confirm", lang)}'

    readback = strings(render)
    return {**draft, "ask": None, "proposal_id": uuid4().hex, "input_method": method,
            "changes": [asdict(change) for change in changes], "readback": readback}, readback


def undo_correction(draft, summary):
    role = draft.get("role", "worker")
    if draft.get("mode"):
        return draft, retry_prompt("finish", draft)
    events = summary["events"]
    active = current_events(events)
    allowed = {"job", "handover", "assessment", "deduction", "payment"}
    event = next((item for item in reversed(events) if item["id"] in active and item["role"] == role
                  and item["kind"] in allowed and item["replaces"]), None)
    if not event:
        return draft, prompt("undo_unavailable")
    old = next((item for item in events if item["id"] == event["replaces"] and item["role"] == role), None)
    if not old:
        return draft, prompt("undo_unavailable")
    change = Change(event["kind"], role, old["data"], event["id"])

    def readback(lang):
        amounts = {"rate_paise": "rate", "payment_paise": "payment", "deduction_paise": "deduction"}
        details = []
        for key, value in old["data"].items():
            current = event["data"].get(key)
            if value == current:
                continue
            field = amounts.get(key, key)
            def display(item):
                if item is None:
                    return {"en": "not recorded", "hi": "दर्ज नहीं", "te": "నమోదు కాలేదు"}[lang]
                return field_text(field, item // 100 if key in amounts else item, lang)
            details.append(f'{label(field, lang)}: {phrase("amend", lang, old=display(current), new=display(value))}')
        return phrase("undo_prompt", lang, details=". ".join(details))

    reply = strings(readback)
    return {**_state("undo", role, {}), "proposal_id": uuid4().hex, "input_method": "undo",
            "changes": [asdict(change)], "readback": reply}, reply


def answer(dialog, yes):
    role = dialog.get("role", "worker")
    if not dialog.get("proposal_id"):
        return dialog, prompt("ready"), []
    if dialog.get("payment_details"):
        reply = prompt("details_saved" if yes else "cancelled")
        if yes:
            reply["save_payment_date"] = True
        return {"role": role}, reply, []
    if overlay := dialog.get("draft_correction"):
        resumed = overlay["after"] if yes else overlay["before"]
        follow = resumed.get("readback") or prompt(resumed["ask"])
        message = strings(lambda lang: phrase("draft_corrected", lang, next=follow[lang])) if yes else follow
        return resumed, message, []
    changes = [Change(**c) for c in dialog["changes"]] if yes else []
    if resumed := dialog.get("resume_after_saved"):
        follow = resumed.get("readback") or prompt(resumed["ask"])
        result = prompt("saved" if yes else "cancelled")
        return resumed, strings(lambda lang: f"{result[lang]} {follow[lang]}"), changes
    return {"role": role}, prompt("saved" if yes else "cancelled"), changes


def agreement(text, lang):
    words = set(text.split())
    if words and words <= set(TERMS[lang]["none"].split()):
        return False
    if words and words <= set(TERMS[lang]["yes"].split()):
        return True
    return None


def is_replacement(text, lang):
    words = normalize(text, lang)
    markers = set(TERMS[lang]["none"].split()) | {"not", "instead"}
    return bool(markers.intersection(words) and len(numbers_in(" ".join(words), lang=lang)) >= 2)


def draft_replacement(text, lang, draft, summary, method):
    if not is_replacement(text, lang):
        return None
    spans = numbers_in(" ".join(normalize(text, lang)), lang=lang)
    if len(spans) != 2:
        return draft, prompt("clarify_correction"), []
    old, new = (span[0] for span in spans)
    fields = draft["fields"]
    editable = {"completed", "quantity", "rate", "delivered", "accepted", "pending", "disputed", "payment", "deduction"}
    words = set(normalize(text, lang))
    named = {key for key, aliases in {
        "rate": {"धार", "दर", "रेट", "ధర", "పీసుకు", "rate"},
        "payment": {"मिले", "भुगतान", "ఇచ్చారు", "చెల్లింపు", "payment"},
        "delivered": {"सौंपे", "दिए", "పూర్తి", "ఇచ్చాను", "delivered"},
        "completed": {"completed", "పూర్తి", "पूरे"},
        "accepted": {"मंजूर", "स्वीकार", "తీసుకున్నారు", "అంగీకరించారు", "accepted"},
    }.items() if words & aliases}
    candidates = [key for key in editable if fields.get(key) == old and (not named or key in named)]
    if not candidates:
        return None
    if len(candidates) != 1 or not 0 <= new <= MAX_RUPEES:
        return draft, prompt("clarify_correction"), []
    field = candidates[0]
    if field in {"quantity", "rate", "payment"} and not new:
        return draft, prompt("clarify_correction"), []
    updated = {**fields, field: new}
    if draft.get("lifecycle") == "handover" and (updated.get("delivered") or 0) > (updated.get("completed") or 0):
        return draft, prompt("clarify_correction"), []
    if draft.get("lifecycle") == "assessment" and sum(updated.get(key) or 0 for key in ("accepted", "pending", "disputed")) > (summary["handover"] or 0):
        return draft, prompt("clarify_correction"), []
    rate = updated.get("rate", (summary["terms"].get("rate_paise") or 0) // 100)
    if rate * max((updated.get(key) or 0 for key in PIECE_FIELDS), default=0) > MAX_RUPEES:
        return draft, prompt("clarify_correction"), []
    after = {**draft, "fields": updated}
    if draft.get("proposal_id"):
        after, _ = _proposal(after, summary, method)
        if not after.get("proposal_id"):
            return draft, prompt("clarify_correction"), []
    reply = strings(lambda local: f'{label(field, local)}: ' +
                    phrase("amend", local, old=field_text(field, old, local), new=field_text(field, new, local)) +
                    f'. {phrase("ask_confirm", local)}')
    overlay = {"before": draft, "after": after}
    return {**draft, "proposal_id": uuid4().hex, "readback": reply, "draft_correction": overlay}, reply, []


def turn(text, lang, dialog, summary, today, method, *, allow_agreement=True):
    role = dialog.get("role", "worker")
    mode, ask = dialog.get("mode"), dialog.get("ask")
    if not mode and (spoken_label := SPOKEN_LABELS[lang].get(" ".join(normalize(text, lang)))):
        return (*begin(spoken_label, dialog, summary), [])
    cues, _, _, words = extract(text, lang, None, None, today)
    if "cancel" in cues:
        if dialog.get("draft_correction") or dialog.get("resume_after_saved"):
            return answer(dialog, False)
        return (*begin("cancel", dialog, summary), [])
    if mode == "job" and ask == "contractor_name":
        spoken = " ".join(words)
        name = " ".join(text.split())
        if spoken == "skip" or (words and words <= set(TERMS[lang]["skip"].split())):
            name = None
        elif len(name) > 80 or not any(char.isalpha() for char in name) or agreement(spoken, lang) is not None:
            return dialog, strings(lambda local: phrase("repeat", local, prompt=phrase(ask, local))), []
        fields = {**dialog["fields"], "contractor_name": name}
        return (*_proposal({**dialog, "fields": fields}, summary, method), [])
    if mode and mode != "undo" and not dialog.get("draft_correction") and not dialog.get("resume_after_saved") and is_replacement(text, lang):
        if change := draft_replacement(text, lang, dialog, summary, method):
            return change
        if summary["terms"]:
            proposed, reply, changes = turn(text, lang, {"role": role}, summary, today, method)
            if proposed.get("proposal_id") and all(change.get("replaces") for change in proposed["changes"]):
                return {**proposed, "resume_after_saved": dialog}, reply, changes
        return dialog, prompt("clarify_correction"), []
    if ask != "description" and ("unsupported_number" in cues or re.search(r"(?:^|\s)[-−]\d|\d\.\d", text)):
        return dialog, retry_prompt("whole_only", dialog), []
    if not mode and summary["terms"] and ("పూర్తి కాలేదు" in text or "पूरे नहीं हुए" in text):
        return dialog, prompt("clarify_correction"), []
    if not mode and "query" not in cues and (context := dialog.get("correction_context")):
        choice_words = {
            "quantity": {"संख्या", "గినతి", "సంఖ్య", "assigned"},
            "handover": {"सौंपे", "दिए", "అప్పగించిన", "ఇచ్చాను", "completed"},
            "rate": {"दर", "रेट", "ధర", "రేటు", "rate"},
            "payment": {"भुगतान", "मिले", "చెల్లింపు", "అందిన", "payment"},
        }
        choices = [key for key, aliases in choice_words.items() if words & aliases and key in context["candidates"]]
        if len(choices) == 1:
            suffix = {
                "hi": {"quantity": "संख्या", "handover": "पीस दिए", "rate": "दर", "payment": "रुपये मिले"},
                "te": {"quantity": "సంఖ్య", "handover": "పీసులు ఇచ్చాను", "rate": "ధర", "payment": "రూపాయలు వచ్చాయి"},
            }
            suffix["en"] = {"quantity": "pieces", "handover": "pieces delivered", "rate": "rupees per piece", "payment": "rupees received"}
            delimiter = {"hi": "नहीं", "te": "కాదు", "en": "not"}[lang]
            command = f'{context["old"]} {delimiter} {context["new"]} {suffix[lang][choices[0]]}'
            return turn(command, lang, {"role": role}, summary, today, method)
        if len(words) <= 4 and not numbers_in(text, lang=lang):
            return dialog, prompt("clarify_correction"), []

    if not mode and is_replacement(text, lang) and summary["terms"] and "query" not in cues:
        spans = numbers_in(" ".join(normalize(text, lang)), lang=lang)
        if len(spans) >= 2:
            old, new = (span[0] for span in spans[:2])
            last_payment = _existing(summary, "payment")
            old_rate = summary["terms"].get("rate_paise")
            values = {
                "quantity": summary["terms"].get("quantity"), "rate": old_rate // 100 if old_rate is not None else None,
                "handover": summary["handover"],
                "payment": last_payment["data"]["payment_paise"] // 100 if last_payment else None,
            }
            named = cues & {"rate", "handover", "payment"}
            if words & {"పూర్తి", "completed", "सौंपे"}:
                named = {"handover"}
            elif words & {"ఇచ్చారు", "paid", "payment"} and not words & {"కాంట్రాక్టర్", "contractor"}:
                named = {"payment"}
            elif words & {"rate", "పీసుకు", "per"}:
                named = {"rate"}
            if role != "worker" and "accepted" in cues and summary["accepted"] == old and len(spans) == 2:
                if summary["assessment_role"] != role:
                    return dialog, prompt("same_role"), []
                command = {"hi": f"असल {new} मंजूर", "te": f"నిజానికి {new} అంగీకరించారు", "en": f"actually {new} accepted"}[lang]
                return turn(command, lang, dialog, summary, today, method)
            if words & {"संख्या", "సంఖ్య"}:
                named = {"quantity"}
            if not named and "quantity" in cues:
                named = {"quantity", "handover"}
            candidates = [field for field in (named or values) if values[field] == old]
            if role != "worker" or len(spans) != 2 or len(candidates) != 1 or cues & {"accepted", "pending", "disputed", "deduction"}:
                if role == "worker" and len(spans) == 2 and len(candidates) > 1 and not cues & {"accepted", "pending", "disputed", "deduction"}:
                    return {**dialog, "correction_context": {"old": old, "new": new, "candidates": candidates}}, prompt("clarify_correction"), []
                return dialog, prompt("clarify_correction"), []
            correction_words = {
                "hi": {"quantity": f"{new} पीस", "rate": f"दर {new} रुपये", "handover": f"{new} पीस दिए", "payment": f"{new} रुपये मिले"},
                "te": {"quantity": f"{new} పీసులు", "rate": f"ధర {new} రూపాయలు", "handover": f"{new} పీసులు ఇచ్చాను", "payment": f"{new} రూపాయలు వచ్చాయి"},
            }
            correction_words["en"] = {"quantity": f"{new} pieces", "rate": f"rate {new} rupees",
                                      "handover": f"{new} pieces delivered", "payment": f"{new} rupees received"}
            prefix = {"hi": "असल", "te": "నిజానికి", "en": "actually"}[lang]
            return turn(f"{prefix} {correction_words[lang][candidates[0]]}", lang, dialog, summary, today, method)

    role_words = {
        "hi": {"रजिस्टर": "register", "रजिस्‍टर": "register", "ठेकेदार": "contractor", "कामगार": "worker"},
        "te": {"రిజిస్టర్": "register", "పుస్తకం": "register", "కాంట్రాక్టర్": "contractor", "పనివారు": "worker", "పనివారి": "worker"},
        "en": {"register": "register", "contractor": "contractor", "worker": "worker"},
    }[lang]
    named_role = next((value for word, value in role_words.items() if word in words), None)
    if named_role and not mode and not cues & {"query", "fix", "handover", "payment", "accepted", "deduction", "quantity"}:
        return (*begin(named_role, dialog, summary), [])
    if dialog.get("proposal_id"):
        if allow_agreement and (yes := agreement(" ".join(words), lang)) is not None:
            if not yes and mode == "job" and dialog.get("lifecycle") and not dialog.get("draft_correction"):
                return (*voice_back(dialog, summary), [])
            return answer(dialog, yes)
        if mode in {"undo", "payment_date"} or dialog.get("draft_correction") or dialog.get("resume_after_saved") or not cues & {"fix", "none"}:
            return dialog, retry_prompt("confirm_retry", dialog), []
        dialog = {key: value for key, value in dialog.items() if key not in {"proposal_id", "changes", "readback"}}

    balance_question = bool(words & {"कितना", "कितने", "कितनी", "क्यों", "समझाइए", "ఎంత", "ఎన్ని", "ఎందుకు", "వివరించండి", "why", "how", "explain"})
    if not mode and "query" in cues and (balance_question or not cues & {
        "fix", "agreement", "deduction", "accepted", "handover", "payment", "rate"
    }):
        slip = bool(words & {"hi": {"पर्ची", "पर्चा"}, "te": {"చీటీ", "చిట్టీ"}, "en": {"statement", "slip"}}[lang])
        return (*begin("slip" if slip and summary["terms"] else "summary", dialog, summary), [])
    if not mode:
        correction = "fix" in cues
        count_step = guided_count(role, summary)
        if count_step and not words:
            return dialog, strings(lambda local: phrase("repeat_count", local, prompt=phrase(count_step[1], local))), []
        if lang == "en" and not summary["terms"] and "handover" in cues and "quantity" in cues:
            mode = "job"
        elif ("agreement" in cues or "disputed" in cues or correction) and "deduction" in cues and role == "worker":
            mode = "review"
        elif cues & {"accepted", "pending", "disputed"}:
            mode = "assessment"
        elif "deduction" in cues:
            mode = "deduction"
        elif "payment" in cues:
            mode = "payment"
        elif count_step and is_piece_count(text, lang):
            mode, ask = count_step
        elif (cues & {"handover", "all"} or role == "worker" and summary["terms"] and summary["handover"] is None and not correction
              and "quantity" in cues and not cues & {"job", "rate", "money"}):
            mode = "handover"
        elif cues & {"job", "quantity", "rate"} or not summary["terms"] and words:
            mode = "job"
        else:
            return dialog, prompt("ready" if summary["terms"] else "welcome"), []
        new_batch = mode == "job" and (not summary["terms"] or bool(words & {"नया", "नई", "కొత్త", "new"}) and not correction)
        if mode != "job" and not summary["terms"]:
            return dialog, prompt("welcome"), []
        if mode in CONTRACTOR_MODES and role == "worker":
            return dialog, prompt("other_only"), []
        if mode not in CONTRACTOR_MODES and role != "worker":
            return dialog, prompt("worker_only"), []
        if mode == "review" and not _existing(summary, "deduction"):
            return dialog, prompt("missing_deduction"), []
        previous = _existing(summary, mode) if correction and not new_batch else None
        if previous and previous["role"] != role:
            return dialog, prompt("same_role"), []
        old = dict(previous["data"]) if previous and mode in {"job", "assessment"} else {}
        if "rate_paise" in old:
            old["rate"] = old.pop("rate_paise") // 100
        dialog = _state(mode, role, old, new_batch=new_batch, correction=correction)

    cues, incoming, issues, _ = extract(text, lang, mode, ask, today)
    if lang == "en" and mode == "job" and dialog["new_batch"] and not dialog.get("lifecycle") and "handover" in cues and "quantity" in incoming:
        dialog = {**dialog, "completed_work": True}
    if dialog.get("editing_job_field"):
        incoming = {key: value for key, value in incoming.items() if key == ask}
        issues = {key for key in issues if key == ask}
    fields = dict(dialog["fields"])
    if dialog["correction"] and mode == "assessment" and incoming.get("accepted", fields.get("accepted")) != fields.get("accepted") and "pending" not in incoming:
        fields.pop("pending", None)
    if dialog["correction"] and mode == "assessment" and "accepted" in cues and "accepted" not in incoming:
        fields.pop("accepted", None)
        fields.pop("pending", None)
    if mode == "review":
        if "fix" in cues or "disputed" in cues or "none" in cues:
            incoming["review"] = "disputed"
        elif "agreement" in cues or "yes" in cues:
            incoming["review"] = "agreed"
    if incoming.pop("all", False):
        incoming["delivered"] = summary["terms"]["quantity"]
    if "skip" in cues and ask in {"due", "description", "pending", "deduction"}:
        incoming[ask] = None
    if mode in CONTRACTOR_MODES:
        by_kind = {kind: _existing(summary, kind) for kind in ("assessment", "deduction")}
        for kind, touched in (("assessment", mode == "assessment"), ("deduction", mode == "deduction" or "deduction" in incoming)):
            if touched and by_kind[kind] and by_kind[kind]["role"] != role:
                return dialog, prompt("same_role"), []
    for key in issues:
        fields.pop(key, None)
    fields.update(incoming)
    dialog = {**dialog, "fields": fields}
    for key, value in fields.items():
        if type(value) is int and (not 0 <= value <= MAX_RUPEES or value == 0 and key in {"quantity", "rate", "payment"}):
            fields.pop(key)
            next_state, question = _ask(dialog, key, summary)
            return next_state, strings(lambda local: phrase("limit", local, prompt=question[local])), []
    targets = list(REQUIRED[mode])
    if mode == "job" and not dialog["correction"]:
        targets += ["due", "description"]
        if dialog["new_batch"]:
            targets.append("contractor_name")
    elif mode == "job" and ("due" in issues or ask == "due"):
        targets.append("due")
    elif mode == "assessment" and "deduction" in cues and "deduction" not in fields:
        targets.append("deduction")
    for key in targets:
        if key not in fields:
            next_state, question = _ask(dialog, key, summary)
            if key == ask and not incoming:
                retry = "repeat_count" if key in PIECE_FIELDS else "repeat"
                question = strings(lambda local: phrase(retry, local, prompt=question[local]))
            return next_state, question, []
    rate = fields.get("rate", (summary["terms"].get("rate_paise") or 0) // 100)
    quantities = [fields.get(key) or 0 for key in ("quantity", "delivered", "accepted", "pending", "disputed")]
    if mode == "job" and not dialog["new_batch"]:
        quantities += [summary[key] or 0 for key in ("handover", "accepted", "pending", "disputed")]
    if rate * max(quantities) > MAX_RUPEES:
        key = "rate" if mode == "job" else next(k for k in ("delivered", "accepted", "pending", "disputed") if (fields.get(k) or 0) == max(quantities))
        fields.pop(key, None)
        next_state, question = _ask(dialog, key, summary)
        return next_state, strings(lambda local: phrase("limit", local, prompt=question[local])), []
    previous_payment = _existing(summary, "payment") if mode == "payment" and dialog["correction"] else None
    total_before = (summary.get("received_paise") or 0) - (previous_payment["data"]["payment_paise"] if previous_payment else 0)
    if mode == "payment" and total_before + fields["payment"] * 100 > MAX_RUPEES * 100:
        fields.pop("payment")
        next_state, question = _ask(dialog, "payment", summary)
        return next_state, strings(lambda local: phrase("limit", local, prompt=question[local])), []
    dialog.pop("editing_job_field", None)
    return (*_proposal(dialog, summary, method), [])
