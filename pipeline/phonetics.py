"""
Phonetic Normalizer & Roman-to-Devanagari Transliteration Engine.
Ensures Microsoft Azure Edge-TTS Hindi neural models (hi-IN-SwaraNeural, hi-IN-MadhurNeural)
pronounce Hindi words with native accuracy instead of mispronouncing them with English G2P rules.
English loanwords (galaxy, nebula, telescope, boss, protein, etc.) remain in Latin script
for natural bilingual delivery.
"""

from __future__ import annotations

import re
from typing import Dict

# Comprehensive vocabulary mapping Roman Hindi words to authentic Devanagari.
# Ambiguous tokens shared with English (is, in, to, me, do, fail, ki) are handled contextually below.
HINDI_PHONETIC_LEXICON: Dict[str, str] = {
    # Pronouns & Determiners
    "aap": "आप", "aapka": "आपका", "aapki": "आपकी", "aapke": "आपके", "aapko": "आपको",
    "ham": "हम", "hum": "हम", "hamara": "हमारा", "hamari": "हमारी", "hamare": "हमारे",
    "hume": "हमें", "humein": "हमें", "humko": "हमको", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे",
    "mujhe": "मुझे", "mujhko": "मुझको", "main": "मैं", "mai": "मैं",
    "tum": "तुम", "tumhara": "तुम्हारा", "tumhari": "तुम्हारी", "tumhare": "तुम्हारे", "tumhe": "तुम्हें",
    "ye": "ये", "yeh": "ये", "wo": "वो", "woh": "वो", "yahi": "यही", "yehi": "यही", "wohi": "वही", "wahi": "वही",
    "iss": "इस", "uss": "उस",
    "iska": "इसका", "iski": "इसकी", "iske": "इसके", "isko": "इसको", "isme": "इसमें", "isse": "इससे", "ispe": "इसपे",
    "uska": "उसका", "uski": "उसकी", "uske": "उसके", "usko": "उसको", "usme": "उसमें", "usse": "उससे", "uspe": "उसपे",
    "inka": "इनका", "inki": "इनकी", "inke": "इनके", "inko": "इनको", "inhe": "इन्हें", "inme": "इनमें", "inse": "इनसे",
    "unka": "उनका", "unki": "उनकी", "unke": "उनके", "unko": "उनको", "unhe": "उन्हें", "unme": "उनमें", "unse": "उनसे",
    "jinka": "जिनका", "jinki": "जिनकी", "jinke": "जिनके", "jinhe": "जिन्हें", "jinme": "जिनमें", "jinse": "जिनसे",
    "jiska": "जिसका", "jiski": "जिसकी", "jiske": "जिसके", "jisko": "जिसको", "jisme": "जिसमें", "jisse": "जिससे", "jise": "जिसे",
    "apna": "अपना", "apni": "अपनी", "apne": "अपने", "apko": "आपको",
    "sab": "सब", "sabhi": "सभी", "sabse": "सबसे", "sabko": "सबको",
    "saara": "सारा", "saari": "सारी", "saare": "सारे",
    "poora": "पूरा", "poori": "पूरी", "poore": "पूरे", "pura": "पूरा", "puri": "पूरी", "pure": "पूरे",
    "kuch": "कुछ", "kuchh": "कुछ", "koi": "कोई", "kisi": "किसी", "khud": "खुद", "aapas": "आपस",
    "dono": "दोनों", "teeno": "तीनों", "charo": "चारों", "chaaro": "चारों",

    # Auxiliaries & State
    "hai": "है", "hain": "हैं", "ho": "हो", "hoon": "हूँ", "hun": "हूँ",
    "tha": "था", "thi": "थी", "the": "थे",
    "hoga": "होगा", "hogi": "होगी", "honge": "होंगे",
    "hota": "होता", "hoti": "होती", "hote": "होते", "hona": "होना", "hone": "होने", "hokar": "होकर",
    "hua": "हुआ", "hui": "हुई", "hue": "हुए",
    "raha": "रहा", "rahi": "रही", "rahe": "रहे", "rahega": "रहेगा", "rahegi": "रहेगी", "rahenge": "रहेंगे",
    "rehta": "रहता", "rehti": "रहती", "rehte": "रहते", "rehna": "रहना", "rehne": "रहने", "raho": "रहो",
    "sakta": "सकता", "sakti": "सकती", "sakte": "सकते",
    "chuka": "चुका", "chuki": "चुकी", "chuke": "चुके",

    # Action Verbs (Infinitives, Imperatives, Participles)
    "kar": "कर", "karo": "करो", "karna": "करना", "karne": "करने", "karta": "करता", "karti": "करती",
    "karte": "करते", "karein": "करें", "kare": "करे", "karega": "करेगा", "karegi": "करेगी", "karenge": "करेंगे", "karke": "करके",
    "kiya": "किया", "kiye": "किए",
    "rakho": "रखो", "rakh": "रख", "rakhna": "रखना", "rakhne": "रखने", "rakhta": "रखता", "rakhti": "रखती", "rakhte": "रखते", "rakha": "रखा", "rakhi": "रखी", "rakhe": "रखे",
    "lo": "लो", "le": "ले", "lena": "लेना", "lene": "लेने", "leta": "लेता", "leti": "लेती", "lete": "लेते", "liya": "लिया", "liye": "लिए",
    "dena": "देना", "dene": "देने", "deta": "देता", "deti": "देती", "dete": "देते", "dega": "देगा", "degi": "देगी", "denge": "देंगे", "diya": "दिया", "diye": "दिए",
    "piyo": "पियो", "peena": "पीना", "peene": "पीने", "peeta": "पीता", "peeti": "पीती", "peete": "पीते",
    "khao": "खाओ", "khana": "खाना", "khane": "खाने", "khata": "खाता", "khati": "खाती", "khate": "खाते",
    "dekh": "देख", "dekho": "देखो", "dekhna": "देखना", "dekhne": "देखने", "dekha": "देखा", "dekhi": "देखी", "dekhe": "देखे", "dekhlo": "देख लो",
    "dekhta": "देखता", "dekhti": "देखती", "dekhte": "देखते",
    "dikh": "दिख", "dikha": "दिखा", "dikhai": "दिखाई", "dikhaya": "दिखाया", "dikhayi": "दिखायी", "dikhaye": "दिखाए",
    "dikhta": "दिखता", "dikhti": "दिखती", "dikhte": "दिखते", "dikhega": "दिखेगा", "dikhegi": "दिखेगी", "dikhenge": "दिखेंगे",
    "batao": "बताओ", "bata": "बता", "batana": "बताना", "batane": "बताने", "bataya": "बताया", "bataye": "बताए", "batata": "बताता", "batati": "बताती", "batate": "बताते",
    "suno": "सुनो", "sunna": "सुनना", "sunne": "सुनने", "suna": "सुना", "sunati": "सुनाती", "sunata": "सुनाता", "sunate": "सुनाते",
    "paida": "पैदा", "janm": "जन्म",
    "jaan": "जान", "jaano": "जानो", "jaanna": "जानना", "jaante": "जानते", "jaanta": "जानता", "jaanti": "जानती",
    "samajh": "समझ", "samjho": "समझो", "samajhna": "समझना", "samajhne": "समझने", "samajhte": "समझते", "samjha": "समझा",
    "socho": "सोचो", "soch": "सोच", "sochna": "सोचना", "sochne": "सोचने", "sochte": "सोचते", "sochta": "सोचता",
    "likho": "लिखो", "likh": "लिख", "likhna": "लिखना", "likha": "लिखा",
    "padh": "पढ़", "padho": "पढ़ो", "padhna": "पढ़ना", "padhne": "पढ़ने", "padhte": "पढ़ते",
    "maan": "मान", "maano": "मानो", "maante": "मानते", "maanta": "मानता", "maanti": "मानती",
    "kehte": "कहते", "kehta": "कहता", "kehti": "कहती", "kehna": "कहना", "kaha": "कहा",
    "uthna": "उठना", "uthne": "उठने", "uthte": "उठते", "uthta": "उठता", "uthti": "उठती", "uthkar": "उठकर", "utho": "उठो",
    "chhod": "छोड़", "chhodo": "छोड़ो", "chhodkar": "छोड़कर", "chhodna": "छोड़ना", "chhodne": "छोड़ने", "chhodte": "छोड़ते",
    "pighal": "पिघल", "pighle": "पिघले", "pighlega": "पिघलेगा", "pighlegi": "पिघलेगी",
    "pighlate": "पिघलाते", "pighlane": "पिघलाने", "pighlata": "पिघलाता", "pighlati": "पिघलाती",
    "bhigo": "भिगो", "bhigona": "भिगोना", "bhigokar": "भिगोकर", "bhigoya": "भिगोया",
    "ubaal": "उबाल", "ubalo": "उबालो", "ubaalna": "उबालना", "ubaalkar": "उबालकर", "ubla": "उबला",
    "mila": "मिला", "mile": "मिले", "mili": "मिली", "milao": "मिलाओ", "milana": "मिलाना", "milakar": "मिलाकर", "milkar": "मिलकर", "milta": "मिलता", "milti": "मिलती", "milte": "मिलते",
    "badh": "बढ़", "badhao": "बढ़ाओ", "badhana": "बढ़ाना", "badhane": "बढ़ाने", "badhata": "बढ़ाता", "badhati": "बढ़ाती", "badhate": "बढ़ाते", "badhakar": "बढ़ाकर", "badhta": "बढ़ता", "badhti": "बढ़ती", "badhte": "बढ़ते",
    "ghatao": "घटाओ", "ghatana": "घटाना", "ghatane": "घटाने", "ghatata": "घटाता", "ghatati": "घटाती", "ghatate": "घटाते", "ghatakar": "घटाकर",
    "lag": "लग", "laga": "लगा", "lagao": "लगाओ", "lagana": "लगाना", "lagane": "लगाने", "lagata": "लगाता", "lagati": "लगाती", "lagate": "लगाते", "lagakar": "लगाकर", "lagta": "लगता", "lagti": "लगती", "lagte": "लगते",
    "ban": "बन", "bana": "बना", "bani": "बनी", "bane": "बने", "banta": "बनता", "banti": "बनती", "bante": "बनते", "banega": "बनेगा", "banegi": "बनेगी", "banenge": "बनेंगे", "banata": "बनाता", "banati": "बनाती", "banate": "बनाते", "banayega": "बनाएगा", "banayegi": "बनाएगी", "banayenge": "बनाएंगे", "banane": "बनाने",
    "chalo": "चलो", "chal": "चल", "chalna": "चलना", "chalne": "चलने", "chalta": "चलता", "chalti": "चलती", "chalte": "चलते",
    "ruk": "रुक", "ruko": "रुको", "rukna": "रुकना", "rukne": "रुकने", "rukta": "रुकता", "rukti": "रुकती", "rukte": "रुकते", "rukega": "रुकेगा", "ruka": "रुका", "ruki": "रुकी", "ruke": "रुके",
    "rok": "रोक", "roko": "रोको", "rokna": "रोकना", "rokne": "रोकने", "rokta": "रोकता", "rokte": "रोकते",
    "aa": "आ", "aao": "आओ", "aana": "आना", "aane": "आने", "aata": "आता", "aati": "आती", "aate": "आते", "aaye": "आए", "aayi": "आई", "aayega": "आएगा", "aayegi": "आएगी", "aayenge": "आएंगे",
    "jao": "जाओ", "jaana": "जाना", "jaane": "जाने", "jaata": "जाता", "jaati": "जाती", "jaate": "जाते", "jata": "जाता", "jati": "जाती", "jate": "जाते", "jayega": "जाएगा", "jayegi": "जाएगी", "jayenge": "जाएंगे", "jaoge": "जाओगे", "jaaoge": "जाओगे", "gaya": "गया", "gayi": "गई", "gaye": "गए",
    "nikal": "निकल", "nikle": "निकले", "niklega": "निकलेगा", "nikalta": "निकलता", "nikalti": "निकलती", "nikalte": "निकलते", "nikalna": "निकलना",
    "paata": "पाता", "paati": "पाती", "paate": "पाते", "paaya": "पाया", "paayi": "पायी", "paaye": "पाए",
    "takra": "टकरा", "takrana": "टकराना", "takrane": "टकराने", "takraye": "टकराए", "takrayega": "टकराएगा", "takrayegi": "टकराएगी", "takrayengi": "टकराएँगी", "takrayenge": "टकराएंगे", "takrate": "टकराते",
    "chamak": "चमक", "chamakta": "चमकता", "chamakti": "चमकती", "chamakte": "चमकते", "chamakdar": "चमकदार",
    "ghoom": "घूम", "ghoomta": "घूमता", "ghoomti": "घूमती", "ghoomte": "घूमते", "ghoomna": "घूमना", "ghoomne": "घूमने",
    "kheench": "खींच", "kheenchta": "खींचता", "kheenchti": "खींचती", "kheenchte": "खींचते", "kheenchne": "खींचने", "kheenchega": "खींचेगा",
    "toot": "टूट", "toota": "टूटा", "tooti": "टूटी", "toote": "टूटे", "tootna": "टूटना", "tootne": "टूटने",
    "gir": "गिर", "girna": "गिरना", "girne": "गिरने", "girta": "गिरता", "girti": "गिरती", "gira": "गिरा", "gire": "गिरे",
    "hila": "हिला", "hilaya": "हिलाया", "bikhare": "बिखेरे", "bikhre": "बिखरे", "bhar": "भर", "bhara": "भरा", "bhari": "भारी",
    "so": "सो", "sona": "सोना", "sone": "सोने", "sota": "सोता", "soti": "सोती", "sote": "सोते",
    "jag": "जाग", "jagna": "जागना", "jagne": "जागने", "jagte": "जागते",

    # Space, Cosmos, Science & General Hindi Nouns / Adjectives
    "duniya": "दुनिया", "aasmaan": "आसमान", "asman": "आसमान", "antariksh": "अंतरिक्ष", "brahmand": "ब्रह्मांड",
    "tara": "तारा", "tare": "तारे", "taara": "तारा", "taare": "तारे", "suraj": "सूरज", "chand": "चाँद", "dharti": "धरती", "prithvi": "पृथ्वी",
    "chattan": "चट्टान", "pahad": "पहाड़", "dhool": "धूल", "roshni": "रोशनी", "andhera": "अंधेरा", "ujaale": "उजाले", "ujale": "उजाले",
    "dhamaka": "धमाका", "kahani": "कहानी", "janm": "जन्म", "saboot": "सबूत", "jagah": "जगह", "kone": "कोने", "taraf": "तरफ़",
    "naam": "नाम", "kaam": "काम", "baat": "बात", "baatein": "बातें", "log": "लोग", "logon": "लोगों",
    "chhupa": "छुपा", "chhupi": "छुपी", "chhupe": "छुपे", "chupke": "चुपके", "gayab": "गायब", "zinda": "ज़िंदा", "asli": "असली",
    "ajeeb": "अजीब", "khubsurat": "खूबसूरत", "khoobsurat": "खूबसूरत", "thandi": "ठंडी", "thand": "ठंड", "garm": "गर्म", "garmi": "गर्मी",
    "lamba": "लंबा", "lambi": "लंबी", "lambe": "लंबे", "ooncha": "ऊँचा", "oonchi": "ऊँची", "oonche": "ऊँचे",
    "chauda": "चौड़ा", "chaudi": "चौड़ी", "chaude": "चौड़े", "khada": "खड़ा", "khadi": "खड़ी", "khade": "खड़े",
    "naya": "नया", "nayi": "नयी", "naye": "नये", "purana": "पुराना", "purani": "पुरानी", "purane": "पुराने",
    "tezi": "तेज़ी", "tez": "तेज़", "dheere": "धीरे", "dhire": "धीरे", "gehra": "गहरा", "gehri": "गहरी", "gehre": "गहरे",

    # Health, Body, Food & Fitness Nouns
    "subah": "सुबह", "shaam": "शाम", "raat": "रात", "din": "दिन", "dino": "दिनों",
    "ghante": "घंटे", "ghanta": "घंटा", "waqt": "वक़्त", "samay": "समय", "hafte": "हफ़्ते", "mahine": "महीने", "saal": "साल", "saalon": "सालों", "sadiyon": "सदियों",
    "pichhle": "पिछले", "pichle": "पिछले", "pichla": "पिछला", "pichli": "पिछली", "agle": "अगले", "agla": "अगला", "agli": "अगली",
    "paani": "पानी", "charbi": "चर्बी", "pet": "पेट", "kamar": "कमर", "ziddi": "ज़िद्दी", "vajan": "वज़न",
    "fayda": "फ़ायदा", "fayde": "फ़ायदे", "nuksan": "नुक़सान", "galti": "गलती", "galtiyan": "गलतियां",
    "sach": "सच", "jhuth": "झूठ", "khana": "खाना", "bhookh": "भूख", "pyaas": "प्यास", "neend": "नींद",
    "adrak": "अदरक", "nimbu": "नींबू", "dalchini": "दालचीनी", "jeera": "जीरा", "haldi": "हल्दी",
    "lehsun": "लहसुन", "pyaaz": "प्याज़", "sendha": "सेंधा", "namak": "नमक", "chammach": "चम्मच", "chutki": "चुटकी",
    "ras": "रस", "doodh": "दूध", "dahi": "दही", "paneer": "पनीर", "anda": "अंडा", "ande": "अंडे",
    "sharir": "शरीर", "khoon": "खून", "dil": "दिल", "haddi": "हड्डी", "haddiyan": "हड्डियां",
    "aankh": "आँख", "aankhein": "आँखें", "baal": "बाल", "tvacha": "त्वचा",
    "bimari": "बीमारी", "bimariyan": "बीमारियाँ", "ilaj": "इलाज", "nuskha": "नुस्खा", "nuskhe": "नुस्खे", "desi": "देसी",
    "khali": "खाली", "taza": "ताज़ा", "mom": "मोम", "tarah": "तरह", "tarika": "तरीका", "tarike": "तरीके",
    "niyam": "नियम", "aadat": "आदत", "aadatein": "आदतें", "farak": "फ़र्क", "badlav": "बदलाव",

    # Postpositions, Conjunctions & Particles
    "ka": "का", "ke": "के", "ko": "को", "se": "से", "ne": "ने", "mein": "में",
    "par": "पर", "aur": "और", "ya": "या", "bhi": "भी", "toh": "तो",
    "hi": "ही", "na": "ना", "mat": "मत", "nahi": "नहीं", "nahin": "नहीं",
    "lekin": "लेकिन", "magar": "मगर", "balki": "बल्कि", "halanki": "हालाँकि", "jabki": "जबकि",
    "kyunki": "क्योंकि", "isliye": "इसलिए", "taaki": "ताकि", "agar": "अगर", "jab": "जब", "tab": "तब", "ab": "अब", "abhi": "अभी", "phir": "फिर", "fir": "फिर",
    "kya": "क्या", "kyun": "क्यों", "kyon": "क्यों", "kaise": "कैसे", "kaisa": "कैसा", "kaisi": "कैसी", "kaun": "कौन",
    "kahan": "कहाँ", "jahan": "जहाँ", "wahan": "वहाँ", "yahan": "यहाँ", "kab": "कब", "kitna": "कितना", "kitne": "कितने", "kitni": "कितनी",
    "itna": "इतना", "itni": "इतनी", "itne": "इतने", "jitna": "जितना", "jitni": "जितनी", "jitne": "जितने",
    "sirf": "सिर्फ", "bohot": "बहुत", "bahut": "बहुत", "zyada": "ज़्यादा", "kam": "कम", "har": "हर",
    "sahi": "सही", "galat": "गलत", "bilkul": "बिल्कुल", "shayad": "शायद", "matlab": "मतलब", "zaroor": "ज़रूर", "yani": "यानी",
    "pehle": "पहले", "baad": "बाद", "turant": "तुरंत", "hamesha": "हमेशा", "kabhi": "कभी", "roz": "रोज़", "rozana": "रोज़ाना", "guna": "गुना",
    "aaj": "आज", "kal": "कल", "parso": "परसों", "niche": "नीचे", "upar": "ऊपर", "andar": "अंदर", "bahar": "बाहर",
    "beech": "बीच", "paas": "पास", "door": "दूर", "peeche": "पीछे", "aage": "आगे", "paar": "पार", "tak": "तक",
    "saath": "साथ", "bina": "बिना", "alawa": "अलावा", "mutabik": "मुताबिक", "barabar": "बराबर",
    "jaise": "जैसे", "waise": "वैसे", "aise": "ऐसे", "sa": "सा",
    "bada": "बड़ा", "bade": "बड़े", "badi": "बड़ी", "chota": "छोटा", "choti": "छोटी", "chote": "छोटे", "chhota": "छोटा", "chhoti": "छोटी", "chhote": "छोटे",
    "seedha": "सीधा", "seedhe": "सीधे", "shuru": "शुरू", "shuruat": "शुरुआत", "ant": "अंत",
    "aasani": "आसानी", "aasan": "आसान", "mushkil": "मुश्किल",
    "pehla": "पहला", "pehli": "पहली", "doosra": "दूसरा", "doosri": "दूसरी", "doosre": "दूसरे", "dusra": "दूसरा", "dusri": "दूसरी", "dusre": "दूसरे",
    "teesra": "तीसरा", "teesri": "तीसरी", "teesre": "तीसरे",

    # Numbers & Counts
    "ek": "एक", "teen": "तीन", "chaar": "चार", "paanch": "पाँच",
    "chhe": "छह", "che": "छह", "saat": "सात", "aath": "आठ", "nau": "नौ", "das": "दस",
    "gyarah": "ग्यारह", "baarah": "बारह", "terah": "तेरह", "chaudah": "चौदह", "pandrah": "पंद्रह",
    "solah": "सोलह", "satrah": "सत्रह", "athaarah": "अठारह", "unnees": "उन्नीस", "bees": "बीस",
    "chaubees": "चौबीस", "pachees": "पच्चीस", "tees": "तीस", "chalis": "चालीस", "pachaas": "पचास",
    "sattar": "सत्तर", "assi": "अस्सी", "nabbey": "नब्बे", "sau": "सौ",
    "hazaar": "हज़ार", "hazaaro": "हज़ारों", "hazaron": "हज़ारों", "saikdon": "सैकड़ों",
    "lakh": "लाख", "lakhon": "लाखों", "crore": "करोड़", "karod": "करोड़", "karodon": "करोड़ों",
    "arab": "अरब", "arabon": "अरबों", "baar": "बार",
    "aadha": "आधा", "dedh": "डेढ़", "dhai": "ढाई",
}

_ENGLISH_TO_MARKERS = {"compared", "back", "equal", "due", "up", "how", "trying", "unable", "used", "want", "need", "going"}
_ENGLISH_ME_PREV = {"tell", "show", "ask", "give", "follow", "for", "with", "to", "on", "at", "by", "let", "watch", "join", "help", "send"}
_ENGLISH_IS_PREV = {"what", "which", "who", "that", "this", "it", "there", "here", "she", "he"}
_ENGLISH_IS_NEXT = {"a", "an", "the", "not", "so", "very", "only", "less", "more", "called", "older", "made", "still"}
_KI_CONJ_PREV = {
    "hai", "hain", "ho", "tha", "thi", "the", "hoga", "lagta", "dikhaya", "mutabik", "maante",
    "kehte", "jaante", "dekho", "suno", "batao", "chuka", "sach", "twist", "baat", "wajah",
    "kyunki", "isliye", "yahi", "matlab", "ye", "wo",
}


def _clean_tok(w: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]", "", w).lower()


def transliterate_word(word: str, prev_word: str = "", next_word: str = "") -> str:
    """Translates a single Roman token using context for ambiguous Hindi/English homographs."""
    lower_word = word.lower()
    prev_l = _clean_tok(prev_word)
    next_l = _clean_tok(next_word)

    if lower_word == "ki":
        return "कि" if prev_l in _KI_CONJ_PREV else "की"
    if lower_word == "me":
        return "me" if prev_l in _ENGLISH_ME_PREV else "में"
    if lower_word == "to":
        return "to" if prev_l in _ENGLISH_TO_MARKERS else "तो"
    if lower_word == "sun":
        if word[0].isupper():
            return word
        return "सुन" if next_l in ("lo", "liya", "kar", "ke", "rahe", "rahi", "raha") else word
    if lower_word == "in":
        if prev_l in ("shayad", "jab", "par", "lekin", "aur", "ab") and next_l not in ("space", "infrared", "dust", "seconds"):
            return "इन"
        return word
    if lower_word == "is":
        if prev_l in _ENGLISH_IS_PREV or next_l in _ENGLISH_IS_NEXT:
            return word
        if prev_l == "" or prev_l in HINDI_PHONETIC_LEXICON or prev_l == "ki" or next_l in ("ek", "nebula", "galaxy", "black", "blast", "photo", "region", "tarah", "liye", "baat"):
            return "इस"
        return word
    if lower_word == "fail":
        return "फैल" if next_l.startswith(("rah", "ja", "gay", "hokar")) else word
    if lower_word == "do":
        if prev_l in ("what", "how", "why", "you", "we", "they", "to"):
            return word
        if next_l in ("saal", "din", "guna", "log", "baar", "galaxies", "stars", "taraf"):
            return "दो"
        return word
    if lower_word == "jo":
        return "जो"
    if lower_word in HINDI_PHONETIC_LEXICON:
        return HINDI_PHONETIC_LEXICON[lower_word]
    return word


def to_devanagari_phonetic(text: str, prev_word: str = "", next_word: str = "") -> str:
    """
    Translates Roman Hindi words into authentic Devanagari script,
    while leaving English loanwords (galaxy, nebula, boss, protein, etc.)
    and numbers intact for clean bilingual TTS synthesis.
    """
    if not text:
        return ""

    tokens = list(re.finditer(r"[a-zA-Z]+", text))
    if not tokens:
        return text

    # If single token call (e.g. from prepare_speech_with_word_map), honor passed prev_word/next_word
    if len(tokens) == 1:
        w = tokens[0].group(0)
        return text[:tokens[0].start()] + transliterate_word(w, prev_word, next_word) + text[tokens[0].end():]

    # Full-sentence pass: compute local word context for each token
    parts = []
    last_end = 0
    for idx, m in enumerate(tokens):
        parts.append(text[last_end:m.start()])
        pw = tokens[idx - 1].group(0) if idx > 0 else prev_word
        nw = tokens[idx + 1].group(0) if idx + 1 < len(tokens) else next_word
        parts.append(transliterate_word(m.group(0), pw, nw))
        last_end = m.end()
    parts.append(text[last_end:])
    return "".join(parts)
