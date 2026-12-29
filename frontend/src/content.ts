export type Language = 'en' | 'hi'
export type Tool = {
  dashboardAction?: string
  name: string
  description: string
  guide: string
  keywords: string
}
export type Copy = {
  home: string
  skip: string
  features: string
  how: string
  faq: string
  start: string
  menu: string
  language: string
  dark: string
  light: string
  badge: string
  headline: [string, string, string]
  intro: string
  explore: string
  toolsTitle: string
  tools: [Tool, Tool, Tool, Tool]
  tour: [string, string][]
  questions: [string, string][]
  preview: string
  goal: string
  search: string
  noResults: string
  clear: string
  back: string
  next: string
  close: string
  independent: string
  service: string
  serviceNote: string
  dbReady: string
  dbUnavailable: string
  online: string
  offline: string
  checking: string
  retry: string
  missing: string
  returnHome: string
}

export const copy: Record<Language, Copy> = {
  en: {
    home: 'Home',
    skip: 'Skip to content',
    features: 'Study tools',
    how: 'How it works',
    faq: 'FAQs',
    start: 'Get started',
    menu: 'Menu',
    language: 'Language',
    dark: 'Switch to dark mode',
    light: 'Switch to light mode',
    badge: 'Built for RGPV students',
    headline: ['Your AI study', 'partner for', 'RGPV'],
    intro:
      'Understand concepts, explore previous year questions, and solve doubts from photos in English, Hindi, or Hinglish.',
    explore: 'Explore tools',
    toolsTitle: 'Your study toolkit',
    tools: [
      {
        name: 'AI Tutor',
        dashboardAction: 'Choose a subject',
        description: 'Get clear explanations with sources from your syllabus.',
        guide:
          'Choose a subject and unit, then ask about one concept at a time. A supported answer includes a reference to the exact page. If the material is missing, the tutor says so.',
        keywords: 'chat concepts doubts learn explanation पढ़ाई सवाल',
      },
      {
        name: 'PYQ Explorer',
        dashboardAction: 'Choose a subject',
        description: 'Find past exam questions by year, unit, and marks.',
        guide:
          'Narrow verified papers by subject, session, unit or marks. Open a question to check its original paper and page. Repeated questions show what has appeared before, without predicting the next exam.',
        keywords: 'past previous year questions pyqs papers practice repeat परीक्षा पेपर',
      },
      {
        name: 'Photo Solver',
        dashboardAction: 'Choose a subject',
        description: 'Turn a photo of a question into step-by-step help.',
        guide:
          'Crop a single printed question, leaving out names and roll numbers. Check the text and symbols before confirming. Clear linear equations and simple arrow diagrams work best. The app processes images temporarily.',
        keywords: 'image camera scan upload solve math equation फोटो गणित',
      },
      {
        name: 'Syllabus Guide',
        dashboardAction: 'Open dashboard',
        description: 'Explore subjects, units, and topics for your semester.',
        guide:
          'Sign in and open your dashboard. Choose your branch, semester, subject and syllabus version to browse published units, search topics and check the source revision.',
        keywords: 'course branch topic subject unit पाठ्यक्रम विषय',
      },
    ],
    tour: [
      [
        'Choose your syllabus',
        'Match your branch, semester, subject and syllabus version so your questions use the right material.',
      ],
      [
        'Ask in your own words',
        'Type a question in English, Hindi or Hinglish, or check the transcription of a printed question from a photo.',
      ],
      [
        'Check the source',
        'Follow the page reference to verify an explanation. For past questions, check the original paper, session and marks.',
      ],
    ],
    questions: [
      [
        'Is this an official RGPV website?',
        'No. RGPV Scholar AI is an independent study project for RGPV students. Always confirm official notices and exam requirements with the university.',
      ],
      [
        'Can I start studying here today?',
        'Sign in and open your dashboard to check for published syllabuses. If the catalog is empty, the course materials are still awaiting publication.',
      ],
      [
        'Can I ask questions in Hindi or Hinglish?',
        'Yes. The tutor accepts English, Hindi and Hinglish questions. Quoted passages keep the language of their source.',
      ],
      [
        'Where do previous year questions come from?',
        'They come from reviewed exam papers. A missing paper is shown as unavailable. The latest verified paper in the collection may be older than the most recent exam.',
      ],
      [
        'Are my question photos saved?',
        'The app processes images temporarily and does not add them to chat history. Keep personal details out of the frame and check the recognized text before confirming.',
      ],
    ],
    preview:
      'Student access starts with a published syllabus. Select a subject on the dashboard to open its study tools.',
    goal: 'Find a study tool',
    search: 'Search by goal or tool name',
    noResults: 'No matching tools. Try “exam”, “photo” or “topic”.',
    clear: 'Clear search',
    back: 'Back',
    next: 'Next',
    close: 'Close',
    independent: 'An independent student project. No university affiliation.',
    service: 'Service status',
    serviceNote:
      'This checks the API and database setup, not whether course materials are published.',
    dbReady: 'The database is ready for study requests.',
    dbUnavailable: 'Database readiness couldn’t be confirmed.',
    online: 'The study API is responding.',
    offline: 'We couldn’t reach the study API.',
    checking: 'Checking the study API…',
    retry: 'Check again',
    missing: 'We couldn’t find that page.',
    returnHome: 'Back to home',
  },
  hi: {
    home: 'होम',
    skip: 'मुख्य सामग्री पर जाएँ',
    features: 'स्टडी टूल्स',
    how: 'कैसे काम करता है',
    faq: 'आम सवाल',
    start: 'शुरू करें',
    menu: 'मेन्यू',
    language: 'भाषा',
    dark: 'डार्क मोड चुनें',
    light: 'लाइट मोड चुनें',
    badge: 'RGPV के छात्रों के लिए',
    headline: ['RGPV की पढ़ाई में', 'आपका', 'AI साथी'],
    intro: 'कॉन्सेप्ट समझें, पिछले सालों के प्रश्न खोजें और फोटो से सवाल हल करें। हिंदी, अंग्रेज़ी या हिंग्लिश में पूछें।',
    explore: 'टूल्स देखें',
    toolsTitle: 'आपके स्टडी टूल्स',
    tools: [
      {
        name: 'AI ट्यूटर',
        dashboardAction: 'विषय चुनें',
        description: 'अपने सिलेबस के स्रोतों के साथ कॉन्सेप्ट समझें।',
        guide:
          'विषय और यूनिट चुनकर एक बार में एक कॉन्सेप्ट पर सवाल पूछें। जवाब के साथ मूल पेज का संदर्भ देखें। सामग्री उपलब्ध न होने पर ट्यूटर इसकी जानकारी देगा।',
        keywords: 'chat concepts doubts ai tutor पढ़ाई सवाल समझें',
      },
      {
        name: 'पुराने प्रश्नपत्र',
        dashboardAction: 'विषय चुनें',
        description: 'साल, यूनिट और अंकों के हिसाब से प्रश्न खोजें।',
        guide:
          'विषय, सत्र, यूनिट या अंकों से सत्यापित पेपर छाँटें। सवाल का मूल पेपर और पेज देखें। किसी सवाल के दोहराए जाने से अगली परीक्षा में उसके आने की गारंटी नहीं है।',
        keywords: 'pyq past previous papers exam परीक्षा पेपर प्रश्न',
      },
      {
        name: 'फोटो से हल',
        dashboardAction: 'विषय चुनें',
        description: 'सवाल की फोटो से उसका हल चरणों में समझें।',
        guide:
          'एक छपा हुआ सवाल चुनें। नाम और रोल नंबर हटा दें। पुष्टि से पहले शब्द और चिन्ह जाँचें। सरल रैखिक समीकरण और सीधे तीरों वाले चित्रों पर बेहतर परिणाम मिलते हैं। फोटो अस्थायी रूप से प्रोसेस होती है।',
        keywords: 'photo image math camera scan गणित समीकरण',
      },
      {
        name: 'सिलेबस गाइड',
        dashboardAction: 'डैशबोर्ड खोलें',
        description: 'अपने सेमेस्टर के विषय, यूनिट और टॉपिक देखें।',
        guide:
          'साइन इन करके डैशबोर्ड खोलें। ब्रांच, सेमेस्टर, विषय और सिलेबस का संस्करण चुनें। प्रकाशित यूनिट देखें, टॉपिक खोजें और स्रोत का संस्करण जाँचें।',
        keywords: 'syllabus topic unit subject branch पाठ्यक्रम विषय',
      },
    ],
    tour: [
      ['सिलेबस चुनें', 'अपनी ब्रांच, सेमेस्टर, विषय और सिलेबस संस्करण मिलाएँ ताकि सही सामग्री से जवाब मिलें।'],
      [
        'अपने शब्दों में पूछें',
        'हिंदी, अंग्रेज़ी या हिंग्लिश में लिखें। छपे सवाल की फोटो भेजने पर पहले उसके शब्द और चिन्ह जाँचें।',
      ],
      ['स्रोत से मिलाएँ', 'जवाब को मूल पेज से मिलाएँ। पुराने प्रश्नों के लिए प्रश्नपत्र, परीक्षा सत्र और अंक देखें।'],
    ],
    questions: [
      [
        'क्या यह RGPV की आधिकारिक वेबसाइट है?',
        'नहीं। यह छात्रों का स्वतंत्र प्रोजेक्ट है। आधिकारिक सूचना और परीक्षा के नियम विश्वविद्यालय से जाँचें।',
      ],
      [
        'क्या यहाँ अभी पढ़ाई शुरू कर सकते हैं?',
        'साइन इन करके डैशबोर्ड खोलें और प्रकाशित सिलेबस देखें। अगर सूची खाली है, तो पाठ्य सामग्री अभी प्रकाशित नहीं हुई है।',
      ],
      [
        'क्या मैं हिंग्लिश में पूछ सकता हूँ?',
        'हाँ। ट्यूटर हिंदी, अंग्रेज़ी और हिंग्लिश में सवाल लेता है। स्रोत से ली गई पंक्तियाँ मूल भाषा में रहती हैं।',
      ],
      [
        'पुराने सवाल कहाँ से आते हैं?',
        'सवाल जाँचे हुए प्रश्नपत्रों से आते हैं। कोई पेपर उपलब्ध नहीं है तो यह बताया जाएगा। सबसे नया उपलब्ध पेपर पिछली परीक्षा से पुराना हो सकता है।',
      ],
      [
        'क्या मेरी फोटो सेव होती है?',
        'फोटो अस्थायी रूप से प्रोसेस होती है और चैट हिस्ट्री में नहीं जुड़ती। फोटो से निजी जानकारी हटाएँ और पुष्टि से पहले सवाल पढ़ें।',
      ],
    ],
    preview: 'स्टडी टूल खोलने के लिए डैशबोर्ड से विषय और प्रकाशित सिलेबस चुनें।',
    goal: 'स्टडी टूल खोजें',
    search: 'काम या टूल के नाम से खोजें',
    noResults: 'कोई टूल नहीं मिला। “पेपर”, “फोटो” या “विषय” खोजें।',
    clear: 'खोज हटाएँ',
    back: 'पीछे',
    next: 'आगे',
    close: 'बंद करें',
    independent: 'छात्रों का स्वतंत्र प्रोजेक्ट। विश्वविद्यालय से कोई संबद्धता नहीं है।',
    service: 'सेवा की स्थिति',
    serviceNote: 'यह API और डेटाबेस की जाँच है। इससे प्रकाशित पाठ्य सामग्री की पुष्टि नहीं होती।',
    dbReady: 'डेटाबेस स्टडी अनुरोधों के लिए तैयार है।',
    dbUnavailable: 'डेटाबेस की तैयारी की पुष्टि नहीं हो सकी।',
    online: 'स्टडी API जवाब दे रही है।',
    offline: 'स्टडी API से संपर्क नहीं हो पाया।',
    checking: 'स्टडी API की जाँच जारी है…',
    retry: 'फिर से जाँचें',
    missing: 'यह पेज नहीं मिला।',
    returnHome: 'होम पर लौटें',
  },
}
