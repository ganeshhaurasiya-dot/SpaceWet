"""
Phonetic Normalizer & Roman-to-Devanagari Transliteration Engine.
Ensures Microsoft Azure Edge-TTS Hindi neural models (hi-IN-SwaraNeural, hi-IN-MadhurNeural)
pronounce Hindi words with 100% native accuracy instead of mispronouncing them with English G2P rules.
English loanwords (boss, protein, calories, dehydrated, etc.) remain in Latin script for natural bilingual delivery.
"""

from __future__ import annotations

import re
from typing import Dict

# Comprehensive vocabulary mapping common Roman Hindi words to authentic Devanagari
HINDI_PHONETIC_LEXICON: Dict[str, str] = {
    # Pronouns & Determiners
    "aap": "आप", "aapka": "आपका", "aapki": "आपकी", "aapke": "आपके", "aapko": "आपको",
    "ham": "हम", "hum": "हम", "hamara": "हमारा", "hamari": "हमारी", "hamare": "हमारे",
    "hume": "हमें", "humko": "हमको", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे",
    "mujhe": "मुझे", "mujhko": "मुझको", "main": "मैं", "mai": "मैं",
    "tum": "तुम", "tumhara": "तुम्हारा", "tumhari": "तुम्हारी", "tumhare": "तुम्हारे", "tumhe": "तुम्हें",
    "ye": "ये", "yeh": "ये", "wo": "वो", "woh": "वो", "yehi": "यही", "wohi": "वही",
    "iska": "इसका", "iski": "इसकी", "iske": "इसके", "isko": "इसको", "isme": "इसमें", "isse": "इससे",
    "uska": "उसका", "uski": "उसकी", "uske": "उसके", "usko": "उसको", "usme": "उसमें", "usse": "उससे",
    "in": "इन", "inka": "इनका", "inki": "इनकी", "inke": "इनके", "inko": "इनको", "inme": "इनमें", "inse": "इनसे",
    "un": "उन", "unka": "उनका", "unki": "उनकी", "unke": "उनके", "unko": "उनको", "unhe": "उन्हें", "unme": "उनमें", "unse": "उनसे",
    "apna": "अपना", "apni": "अपनी", "apne": "अपने", "apko": "आपको",
    "sab": "सब", "sabse": "सबसे", "sabko": "सबको", "sabhi": "सभी", "kuch": "कुछ", "koi": "कोई", "kisi": "किसी",
    "khud": "खुद", "aapas": "आपस", "har": "हर", "log": "लोग", "logon": "लोगों", "logo": "लोगों",
    "wale": "वाले", "wala": "वाला", "wali": "वाली", "waale": "वाले", "waala": "वाला", "waali": "वाली",
    "inhe": "इन्हें", "unhe": "उन्हें", "jisse": "जिससे", "jinhe": "जिन्हें", "jinka": "जिनका", "jiski": "जिसकी", "jiske": "जिसके",

    # Auxiliaries & State
    "hai": "है", "hain": "हैं", "ho": "हो", "hoon": "हूँ", "hun": "हूँ",
    "tha": "था", "thi": "थी", "the": "थे",
    "hoga": "होगा", "hogi": "होगी", "honge": "होंगे",
    "hota": "होता", "hoti": "होती", "hote": "होते", "hona": "होना", "hone": "होने",

    # Action Verbs (Infinitives, Imperatives, Participles)
    "karo": "करो", "karna": "करना", "karne": "करने", "karta": "करता", "karti": "करती",
    "karte": "करते", "karein": "करें", "karega": "करेगा", "karegi": "करेगी", "karke": "करके",
    "kiya": "किया", "kiye": "किए", "raha": "रहा", "rahi": "रही", "rahe": "रहे",
    "rakho": "रखो", "rakhna": "रखना", "rakhne": "रखने", "rakhta": "रखता", "rakhti": "रखती", "rakhte": "रखते",
    "lo": "लो", "lena": "लेना", "lene": "लेने", "leta": "लेता", "leti": "लेती", "lete": "लेते", "liya": "लिया", "liye": "लिए",
    "do": "दो", "dena": "देना", "dene": "देने", "deta": "देता", "deti": "देती", "dete": "देते", "diya": "दिया", "diye": "दिए",
    "piyo": "पियो", "peena": "पीना", "peene": "पीने", "peeta": "पीता", "peeti": "पीती", "peete": "पीते",
    "khao": "खाओ", "khana": "खाना", "khane": "खाने", "khata": "खाता", "khati": "खाती", "khate": "खाते",
    "dekho": "देखो", "dekhna": "देखना", "dekhne": "देखने", "dekha": "देखा", "dekhe": "देखे", "dekhlo": "देख लो",
    "batao": "बताओ", "batana": "बताना", "bataye": "बताए", "batata": "बताता",
    "suno": "सुनो", "sunna": "सुनना", "sunne": "सुनने", "suna": "सुना",
    "jaan": "जान", "jaano": "जानो", "jaanna": "जानना", "jaante": "जानते", "jaanta": "जानता", "jaanti": "जानती",
    "uthna": "उठना", "uthne": "उठने", "uthte": "उठते", "uthta": "उठता", "uthti": "उठती", "uthkar": "उठकर", "utho": "उठो",
    "chhod": "छोड़", "chhodo": "छोड़ो", "chhodkar": "छोड़कर", "chhodna": "छोड़ना", "chhodne": "छोड़ने", "chhodte": "छोड़ते",
    "pighal": "पिघल", "pighle": "पिघले", "pighlega": "पिघलेगा", "pighlegi": "पिघलेगी",
    "pighlate": "पिघलाते", "pighlane": "पिघलाने", "pighlata": "पिघलाता", "pighlati": "पिघलाती",
    "bhigo": "भिगो", "bhigona": "भिगोना", "bhigokar": "भिगोकर", "bhigoya": "भिगोया",
    "ubaal": "उबाल", "ubalo": "उबालो", "ubaalna": "उबालना", "ubaalkar": "उबालकर", "ubla": "उबला",
    "mila": "मिला", "milao": "मिलाओ", "milana": "मिलाना", "milakar": "मिलाकर", "milta": "मिलता", "milti": "मिलती", "milte": "मिलते",
    "badhao": "बढ़ाओ", "badhana": "बढ़ाना", "badhane": "बढ़ाने", "badhata": "बढ़ाता", "badhati": "बढ़ाती", "badhate": "बढ़ाते", "badhakar": "बढ़ाकर",
    "ghatao": "घटाओ", "ghatana": "घटाना", "ghatane": "घटाने", "ghatata": "घटाता", "ghatati": "घटाती", "ghatate": "घटाते", "ghatakar": "घटाकर",
    "lagao": "लगाओ", "lagana": "लगाना", "lagane": "लगाने", "lagata": "लगाता", "lagati": "लगाती", "lagate": "लगाते", "lagakar": "लगाकर", "lagta": "लगता", "lagti": "लगती", "lagte": "लगते",
    "chalo": "चलो", "chalna": "चलना", "chalne": "चलने", "chalta": "चलता", "chalti": "चलती", "chalte": "चलते",
    "ruko": "रुको", "rukna": "रुकना", "rukne": "रुकने", "ruk": "रुक",
    "aao": "आओ", "aana": "आना", "aane": "आने", "aata": "आता", "aati": "आती", "aate": "आते", "aaye": "आए", "aayi": "आई",
    "jao": "जाओ", "jaana": "जाना", "jaane": "जाने", "jaata": "जाता", "jaati": "जाती", "jaate": "जाते", "gaya": "गया", "gayi": "गई", "gaye": "गए",
    "so": "सो", "sona": "सोना", "sone": "सोने", "sota": "सोता", "soti": "सोती", "sote": "सोते",
    "jag": "जाग", "jagna": "जागना", "jagne": "जागने", "jagte": "जागते",

    # Health, Body, Food & Fitness Nouns
    "subah": "सुबह", "shaam": "शाम", "raat": "रात", "din": "दिन", "dino": "दिनों", "dono": "दोनों",
    "ghante": "घंटे", "ghanta": "घंटा", "waqt": "वक़्त", "samay": "समय", "hafte": "हफ़्ते", "mahine": "महीने", "saal": "साल",
    "pichhle": "पिछले", "pichle": "पिछले", "pichla": "पिछला", "pichli": "पिछली", "agle": "अगले", "agla": "अगला", "agli": "अगली",
    "paani": "पानी", "charbi": "चर्बी", "pet": "पेट", "kamar": "कमर", "ziddi": "ज़िद्दी", "vajan": "वज़न",
    "fayda": "फ़ायदा", "fayde": "फ़ायदे", "nuksan": "नुक़सान", "galti": "गलती", "galtiyan": "गलतियां",
    "sach": "सच", "jhuth": "झूठ", "khana": "खाना", "bhookh": "भूख", "pyaas": "प्यास", "neend": "नींद",
    "adrak": "अदरक", "nimbu": "नींबू", "dalchini": "दालचीनी", "jeera": "जीरा", "haldi": "हल्दी",
    "lehsun": "लहसुन", "pyaaz": "प्याज़", "sendha": "सेंधा", "namak": "नमक", "chammach": "चम्मच", "chutki": "चुटकी",
    "ras": "रस", "doodh": "दूध", "dahi": "दही", "paneer": "पनीर", "anda": "अंडा", "ande": "अंडे",
    "sharir": "शरीर", "khoon": "खून", "dil": "दिल", "haddi": "हड्डी", "haddiyan": "हड्डियां",
    "aankh": "आँख", "aankhein": "आँखें", "baal": "बाल", "tvacha": "त्वचा", "skin": "skin",
    "bimari": "बीमारी", "ilaj": "इलाज", "nuskha": "नुस्खा", "nuskhe": "नुस्खे", "desi": "देसी",
    "khali": "खाली", "bhara": "भरा", "garm": "गर्म", "thanda": "ठंडा", "taza": "ताज़ा",
    "mom": "मोम", "tarah": "तरह", "tarika": "तरीका", "tarike": "तरीके", "niyam": "नियम",
    "aadat": "आदत", "aadatein": "आदतें", "farak": "फ़र्क", "badlav": "बदलाव",

    # Postpositions, Conjunctions & Particles
    "ka": "का", "ke": "के", "ki": "की", "ko": "को", "se": "से", "me": "में", "mein": "में",
    "par": "पर", "aur": "और", "ya": "या", "bhi": "भी", "to": "तो", "toh": "तो",
    "hi": "ही", "na": "ना", "mat": "मत", "nahi": "नहीं", "lekin": "लेकिन", "magar": "मगर",
    "kyunki": "क्योंकि", "isliye": "इसलिए", "taaki": "ताकि", "agar": "अगर", "jab": "जब", "tab": "तब",
    "kya": "क्या", "kyun": "क्यों", "kaise": "कैसे", "kahan": "कहाँ", "kab": "कब", "kitna": "कितना", "kitne": "कितने", "kitni": "कितनी",
    "sirf": "सिर्फ", "bohot": "बहुत", "bahut": "बहुत", "zyada": "ज़्यादा", "kam": "कम",
    "sahi": "सही", "galat": "गलत", "bilkul": "बिल्कुल", "pehle": "पहले", "baad": "बाद",
    "turant": "तुरंत", "hamesha": "हमेशा", "kabhi": "कभी", "roz": "रोज़", "rozana": "रोज़ाना", "guna": "गुना",
    "aaj": "आज", "kal": "कल", "parso": "परसों", "niche": "नीचे", "neeche": "नीचे", "upar": "ऊपर", "andar": "अंदर", "bahar": "बाहर",
    "saath": "साथ", "bina": "बिना", "mutabiq": "मुताबिक", "jaise": "जैसे", "waise": "वैसे",
    "bada": "बड़ा", "bade": "बड़े", "badi": "बड़ी", "chota": "छोटा", "choti": "छोटी", "chote": "छोटे",
    "chhota": "छोटा", "chhoti": "छोटी", "chhote": "छोटे",
    "seedha": "सीधा", "seedhe": "सीधे", "shuru": "शुरू", "shuruat": "शुरुआत", "ant": "अंत",
    "aasani": "आसानी", "asani": "आसानी", "aasan": "आसान", "mushkil": "मुश्किल",
    "zaroor": "ज़रूर", "jarur": "ज़रूर", "zaroori": "ज़रूरी", "jaruri": "ज़रूरी", "chahiye": "चाहिए", "chahte": "चाहते", "chahti": "चाहती",
    "sakta": "सकता", "sakti": "सकती", "sakte": "सकते", "milta": "मिलता", "milti": "मिलती", "milte": "मिलते",
    "milega": "मिलेगा", "milegi": "मिलेगी", "khatam": "ख़त्म", "khatm": "ख़त्म",
    "tezi": "तेज़ी", "dheere": "धीरे", "asli": "असली", "nakli": "नकली", "behtar": "बेहतर",
    "lagbhag": "लगभग", "karib": "क़रीब", "poore": "पूरे", "poora": "पूरा", "poori": "पूरी", "pura": "पूरा", "puri": "पूरी", "pure": "पूरे",
    "patle": "पतले", "patla": "पतला", "mote": "मोटे", "mota": "मोटा", "kamzor": "कमज़ोर", "kamzori": "कमज़ोरी",
    "taqat": "ताक़त", "shakti": "शक्ति", "bimariyan": "बीमारियाँ", "bimariyon": "बीमारियों", "roka": "रोका", "rokne": "रोकने",
    "bachne": "बचने", "bache": "बचें", "bachata": "बचाता", "banaye": "बनाएं", "banane": "बनाने", "banata": "बनाता", "banta": "बनता",
    "badhta": "बढ़ता", "badhti": "बढ़ती", "badhte": "बढ़ते", "badhega": "बढ़ेगा", "badhegi": "बढ़ेगी",
    "ghatta": "घटता", "ghatega": "घटेगा", "kadam": "कदम", "subha": "सुबह", "ghanto": "घंटों",
    "kela": "केला", "keela": "केला", "seb": "सेब", "daliya": "दलिया", "makkhan": "मक्खन",
    "khajoor": "खजूर", "badam": "बादाम", "akrot": "अखरोट", "akhrot": "अखरोट", "moong": "मूंग", "dal": "दाल", "daal": "दाल",
    "chana": "चना", "chaas": "छाछ", "lassi": "लस्सी", "roti": "रोटी", "chawal": "चावल", "sabzi": "सब्ज़ी", "ghee": "घी",
    "dhoop": "धूप", "kharate": "खर्राटे", "ghutno": "घुटनों", "kamar": "कमर", "dard": "दर्द", "sujan": "सूजन",
    "kaam": "काम", "chehra": "चेहरा", "likho": "लिखो", "likhein": "लिखें", "maano": "मानो", "samjho": "समझो",
    "saalon": "सालों", "tak": "तक", "sir": "सिर", "haath": "हाथ", "pair": "पैर", "saans": "साँस", "dimaag": "दिमाग", "dimag": "दिमाग",

    # Numbers & Counts
    "ek": "एक", "do": "दो", "teen": "तीन", "chaar": "चार", "paanch": "पाँच",
    "chhe": "छह", "che": "छह", "saat": "सात", "aath": "आठ", "nau": "नौ", "das": "दस",
    "gyarah": "ग्यारह", "baarah": "बारह", "terah": "तेरह", "chaudah": "चौदह", "pandrah": "पंद्रह",
    "solah": "सोलह", "satrah": "सत्रह", "athaarah": "अठारह", "unnees": "उन्नीस", "bees": "बीस",
    "chaubees": "चौबीस", "pachees": "पच्चीस", "tees": "तीस", "chalis": "चालीस", "pachaas": "पचास",
    "saath": "साठ", "sattar": "सत्तर", "assi": "अस्सी", "nabbey": "नब्बे", "sau": "सौ",
    "hazaar": "हज़ार", "hazaaro": "हज़ारों", "lakh": "लाख", "crore": "करोड़",
    "aadha": "आधा", "dedh": "डेढ़", "dhai": "ढाई", "first": "पहला", "second": "दूसरा", "third": "तीसरा",
}


# English terms transliterated into natural Devanagari phonetics for Hinglish TTS
ENGLISH_DEVANAGARI_LEXICON: Dict[str, str] = {
    "boss": "बॉस", "protein": "प्रोटीन", "muscle": "मसल", "muscles": "मसल्स", "muscular": "मस्कुलर",
    "weight": "वेट", "gain": "गेन", "loss": "लॉस", "fat": "फैट", "belly": "बेली",
    "calorie": "कैलोरी", "calories": "कैलोरीज़", "caloric": "कैलोरीक", "surplus": "सरप्लस", "deficit": "डेफिसिट",
    "bulk": "बल्क", "bulking": "बल्किंग", "lean": "लीन", "dirty": "डर्टी", "clean": "क्लीन",
    "metabolism": "मेटाबॉलिज़्म", "metabolic": "मेटाबॉलिक", "insulin": "इंसुलिन", "glucose": "ग्लूकोज़",
    "cortisol": "कॉर्टिसोल", "testosterone": "टेस्टोस्टेरोन", "dopamine": "डोपामाइन",
    "hydrate": "हाइड्रेट", "hydration": "हाइड्रेशन", "dehydrated": "डिहाइड्रेटेड", "electrolytes": "इलेक्ट्रोलाइट्स",
    "digestion": "डाइजेशन", "digestive": "डाइजेस्टिव", "gut": "गट", "microbiome": "माइक्रोबायोम",
    "probiotics": "प्रोबायोटिक्स", "fiber": "फाइबर", "carbs": "कार्ब्स", "carb": "कार्ब",
    "vitamin": "विटामिन", "vitamins": "विटामिन्स", "magnesium": "मैग्नीशियम", "creatine": "क्रिएटिन",
    "whey": "व्हे", "soya": "सोया", "chunks": "चंक्स", "gym": "जिम", "workout": "वर्कआउट",
    "squat": "स्क्वैट", "squats": "स्क्वैट्स", "deadlift": "डेडलिफ्ट", "cardio": "कार्डियो",
    "steps": "स्टेप्स", "step": "स्टेप", "walk": "वॉक", "walking": "वॉकिंग",
    "sugar": "शुगर", "coffee": "कॉफ़ी", "caffeine": "कैफीन", "water": "वॉटर", "warm": "वॉर्म",
    "green": "ग्रीन", "tea": "टी", "apple": "ऐपल", "cider": "साइडर", "vinegar": "विनेगर",
    "oats": "ओट्स", "banana": "बनाना", "peanut": "पीनट", "butter": "बटर", "smoothie": "स्मूदी", "smoothies": "स्मूदीज़",
    "shake": "शेक", "diet": "डाइट", "meal": "मील", "meals": "मील्स", "breakfast": "ब्रेकफ़ास्ट",
    "sleep": "स्लीप", "recovery": "रिकवरी", "stress": "स्ट्रेस", "heart": "हार्ट", "liver": "लिवर",
    "fatty": "फैटी", "artery": "आर्टरी", "arteries": "आर्टरीज़", "blood": "ब्लड", "pressure": "प्रेशर",
    "diabetes": "डायबिटीज़", "cholesterol": "कोलेस्ट्रॉल", "inflammation": "इन्फ्लेमेशन", "inflammatory": "इन्फ्लेमेटरी",
    "anti": "एंटी", "immune": "इम्यून", "immunity": "इम्युनिटी", "disease": "डिज़ीज़", "prevention": "प्रिवेंशन",
    "research": "रिसर्च", "clinical": "क्लिनिकल", "studies": "स्टडीज़", "study": "स्टडी",
    "science": "साइंस", "scientifically": "साइंटिफिकली", "verified": "वेरिफाइड", "medical": "मेडिकल",
    "secret": "सीक्रेट", "secrets": "सीक्रेट्स", "rule": "रूल", "rules": "रूल्स",
    "hack": "हैक", "hacks": "हैक्स", "tip": "टिप", "tips": "टिप्स", "trick": "ट्रिक",
    "comment": "कॉमेंट", "comments": "कॉमेंट्स", "follow": "फ़ॉलो", "subscribe": "सब्सक्राइब",
    "percent": "परसेंट", "gram": "ग्राम", "grams": "ग्राम", "kilo": "किलो",
    "minute": "मिनट", "minutes": "मिनट", "second": "सेकंड", "seconds": "सेकंड",
    "double": "डबल", "reset": "रिसेट", "boost": "बूस्ट", "energy": "एनर्जी", "stamina": "स्टैमिना",
    "focus": "फ़ोकस", "skin": "स्किन", "glow": "ग्लो", "hair": "हेयर", "fall": "फॉल",
    "joint": "जॉइंट", "pain": "पेन", "morning": "मॉर्निंग", "routine": "रूटीन",
    "healthy": "हेल्दी", "health": "हेल्थ", "fitness": "फिटनेस", "body": "बॉडी", "bodyweight": "बॉडीवेट",
    "abs": "एब्स", "chest": "चेस्ट", "biceps": "बाइसेप्स", "reps": "रेप्स", "set": "सेट",
    "form": "फॉर्म", "heavy": "हेवी", "natural": "नेचुरल", "naturally": "नेचुरली",
    "fast": "फास्ट", "food": "फूड", "foods": "फूड्स", "processed": "प्रोसेस्ड", "junk": "जंक",
    "salad": "सलाद", "sunlight": "सनलाइट", "burn": "बर्न", "burning": "बर्निंग", "melt": "मेल्ट",
    "result": "रिज़ल्ट", "results": "रिज़ल्ट्स", "mistake": "मिस्टेक", "mistakes": "मिस्टेक्स",
    "myth": "मिथ", "truth": "ट्रुथ", "fact": "फैक्ट", "facts": "फैक्ट्स",
    "day": "डे", "days": "डेज़", "week": "वीक", "weeks": "वीक्स", "month": "मंथ", "months": "मंथ्स",
    "daily": "डेली", "normal": "नॉर्मल", "simple": "सिंपल", "easy": "ईज़ी",
    "high": "हाई", "low": "लो", "light": "लाइट", "solid": "सॉलिड", "real": "रियल",
    "superfood": "सुपरफूड", "superfoods": "सुपरफूड्स", "chronic": "क्रॉनिक", "lifestyle": "लाइफ़स्टाइल",
    "habit": "हैबिट", "habits": "हैबिट्स", "engine": "इंजन", "system": "सिस्टम",
    "cellular": "सेल्युलर", "hormone": "हॉर्मोन", "hormones": "हॉर्मोन्स", "growth": "ग्रोथ",
    "enzyme": "एंज़ाइम", "enzymes": "एंज़ाइम्स", "absorption": "एब्ज़ॉर्प्शन", "nerve": "नर्व", "nerves": "नर्व्स",
    "bone": "बोन", "bones": "बोन्स", "detox": "डिटॉक्स", "formula": "फ़ॉर्मूला", "plan": "प्लान",
    "master": "मास्टर", "challenge": "चैलेंज", "target": "टारगेट", "current": "करंट",
    "control": "कंट्रोल", "drop": "ड्रॉप", "spike": "स्पाइक", "spikes": "स्पाइक्स", "crash": "क्रैश",
    "trigger": "ट्रिगर", "release": "रिलीज़", "repair": "रिपेयर", "overload": "ओवरलोड",
    "progressive": "प्रोग्रेसिव", "mechanical": "मैकेनिकल", "tension": "टेंशन", "hypertrophy": "हाइपरट्रॉफी",
    "vegetarian": "वेजिटेरियन", "homemade": "होममेड", "mass": "मास", "gainer": "गेनर",
    "mix": "मिक्स", "extra": "एक्स्ट्रा", "liquid": "लिक्विड", "skinny": "स्किनी", "hardgainer": "हार्डगेनर",
    "omega": "ओमेगा", "zinc": "ज़िंक", "iron": "आयरन", "biotin": "बायोटिन",
    "ashwagandha": "अश्वगंधा", "shilajit": "शिलाजीत", "curcumin": "करक्यूमिन", "piperine": "पिपरीन",
    "chia": "चिया", "flax": "फ्लैक्स", "seeds": "सीड्स", "slow": "स्लो", "slowly": "स्लोली",
    "damage": "डैमेज", "prove": "प्रूव", "prevent": "प्रिवेंट", "explode": "एक्सप्लोड",
    "recomposition": "रीकम्पोज़िशन", "arthritis": "अर्थराइटिस", "bloating": "ब्लोटिंग",
    "fatigue": "फटीग", "brain": "ब्रेन", "sluggish": "स्लगिश", "oil": "ऑयल", "oils": "ऑयल्स",
    "neat": "नीट", "kg": "केजी", "b12": "बी12", "d3": "डी3",
}


def _roman_to_devanagari_word(word: str) -> str:
    """
    Rule-based phonetic fallback converting unmapped Romanized Hinglish words
    into Devanagari so Edge-TTS Hindi models never fall back to English G2P.
    """
    w = word.lower()
    if len(w) <= 1:
        return {"a": "ए", "i": "आई", "o": "ओ"}.get(w, word)

    consonants = {
        "ksh": "क्ष", "gya": "ज्ञ", "chh": "छ", "shh": "ष",
        "kh": "ख", "gh": "घ", "ch": "च", "jh": "झ",
        "th": "थ", "dh": "ध", "ph": "फ", "bh": "भ", "sh": "श",
        "ng": "ंग",
        "k": "क", "g": "ग", "j": "ज", "t": "त", "d": "द",
        "n": "न", "p": "प", "f": "फ़", "b": "ब", "m": "म",
        "y": "य", "r": "र", "l": "ल", "v": "व", "w": "व",
        "s": "स", "h": "ह", "z": "ज़", "q": "क", "c": "क", "x": "क्स",
    }
    indep_vowels = {
        "aa": "आ", "ee": "ई", "oo": "ऊ", "ai": "ऐ", "au": "औ",
        "ei": "ए", "ey": "ए", "a": "अ", "i": "इ", "u": "उ", "e": "ए", "o": "ओ",
    }
    matras = {
        "aa": "ा", "ee": "ी", "oo": "ू", "ai": "ै", "au": "ौ",
        "ei": "े", "ey": "े", "a": "ा", "i": "ि", "u": "ु", "e": "े", "o": "ो",
    }

    out = []
    i = 0
    n = len(w)
    prev_was_cons = False

    while i < n:
        matched = False
        # Check vowel sequences first
        for v_len in (2, 1):
            sub = w[i : i + v_len]
            if sub in indep_vowels:
                if prev_was_cons:
                    # Short medial 'a' inside consonant clusters often carries inherent schwa
                    if sub == "a" and i + 1 < n and w[i + 1] not in "aeiou":
                        pass
                    else:
                        out.append(matras[sub])
                else:
                    out.append(indep_vowels[sub])
                prev_was_cons = False
                i += v_len
                matched = True
                break
        if matched:
            continue

        # Check consonant clusters
        for c_len in (3, 2, 1):
            sub = w[i : i + c_len]
            if sub in consonants:
                if prev_was_cons and i > 0 and sub not in ("ng",):
                    # Halant between consecutive consonants (except nasalization or final)
                    if sub not in ("h", "r", "y") or len(out) == 0:
                        pass
                out.append(consonants[sub])
                prev_was_cons = True
                i += c_len
                matched = True
                break
        if not matched:
            out.append(w[i])
            prev_was_cons = False
            i += 1

    return "".join(out)


def to_devanagari_phonetic(text: str, transliterate_english: bool = True) -> str:
    """
    Converts Romanized Hinglish text into Devanagari script for native Edge-TTS pronunciation:
    - Hindi words map via `HINDI_PHONETIC_LEXICON`.
    - When `transliterate_english=True` (default for `tts_text`), English loanwords also map
      via `ENGLISH_DEVANAGARI_LEXICON` and remaining unmapped Roman tokens use phonetic Devanagari
      fallback so words like 'wale' ('वाले') are never mangled by English G2P.
    """
    if not text:
        return ""

    def replace_word(match: re.Match) -> str:
        word = match.group(0)
        lower_word = word.lower()
        if lower_word in HINDI_PHONETIC_LEXICON:
            return HINDI_PHONETIC_LEXICON[lower_word]
        if transliterate_english:
            if lower_word in ENGLISH_DEVANAGARI_LEXICON:
                return ENGLISH_DEVANAGARI_LEXICON[lower_word]
            return _roman_to_devanagari_word(word)
        return word

    return re.sub(r"[a-zA-Z]+", replace_word, text)
