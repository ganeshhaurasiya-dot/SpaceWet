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
    "sab": "सब", "sabse": "सबसे", "sabko": "सबको", "kuch": "कुछ", "koi": "कोई", "kisi": "किसी",
    "khud": "खुद", "aapas": "आपस",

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
    "turant": "तुरंत", "hamesha": "हमेशा", "kabhi": "कभी", "roz": "रोज़", "guna": "गुना",
    "aaj": "आज", "kal": "कल", "parso": "परसों", "niche": "नीचे", "upar": "ऊपर", "andar": "अंदर", "bahar": "बाहर",
    "saath": "साथ", "bina": "बिना", "mutabiq": "मुताबिक", "jaise": "जैसे", "waise": "वैसे",
    "bada": "बड़ा", "bade": "बड़े", "badi": "बड़ी", "chota": "छोटा", "choti": "छोटी", "chote": "छोटे",
    "seedha": "सीधा", "seedhe": "सीधे", "shuru": "शुरू", "shuruat": "शुरुआत", "ant": "अंत",
    "aasani": "आसानी", "aasan": "आसान", "mushkil": "मुश्किल",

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


def to_devanagari_phonetic(text: str) -> str:
    """
    Translates Roman Hindi words into authentic Devanagari script,
    while leaving English loanwords (boss, protein, metabolism, calories, etc.)
    and numbers intact for clean bilingual TTS synthesis.
    """
    if not text:
        return ""

    def replace_word(match: re.Match) -> str:
        word = match.group(0)
        lower_word = word.lower()
        if lower_word in HINDI_PHONETIC_LEXICON:
            return HINDI_PHONETIC_LEXICON[lower_word]
        return word

    # Replace word tokens matching Hindi vocabulary
    return re.sub(r"[a-zA-Z]+", replace_word, text)
