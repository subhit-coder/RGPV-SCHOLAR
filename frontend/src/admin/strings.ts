export const adminText = {
  en: {
    heading: 'Admin uploads',
    back: 'Back to account',
    private: 'Private intake',
    intro:
      'Add official syllabi and previous-year papers. Uploads are private drafts until reviewed and published separately.',
    denied: 'Uploader access required. Sign in with the account designated for document intake.',
    form: 'Add a PDF',
    uploadOnly:
      'Your account can submit new PDFs only. A separate authorized person reviews and publishes them.',
    kind: 'Document type',
    syllabus: 'Syllabus',
    exam: 'Previous-year paper',
    notes: 'Notes',
    title: 'Document title',
    example: 'Example: AL-501 Operating Systems · November 2023',
    rights: 'Reuse permission reference',
    rightsHint:
      'Enter the permission or licence reference. Do not paste credentials or personal details.',
    source: 'Official source URL (optional)',
    pdf: 'PDF file',
    limit: 'PDF only, up to 6 MiB. The server checks the file before saving.',
    submit: 'Save private draft',
    pending: 'Saving draft…',
    success: 'Private draft saved. Extraction is queued. This does not publish the document.',
    invalid:
      'Check the title, reuse permission reference (12 to 1,000 characters), source link and PDF.',
    invalidPdf: 'Choose a non-empty PDF file no larger than 6 MiB.',
    conflict:
      'This PDF may already be registered, or the pending upload differs. Ask the reviewer to check before you retry.',
    unavailable:
      'The upload could not be confirmed. Ask the reviewer to check whether it saved before you retry.',
  },
  hi: {
    heading: 'एडमिन अपलोड',
    back: 'खाते पर वापस जाएँ',
    private: 'निजी अपलोड',
    intro:
      'आधिकारिक सिलेबस और पिछले वर्षों के प्रश्नपत्र जोड़ें। समीक्षा और अलग से प्रकाशन होने तक फ़ाइलें निजी ड्राफ़्ट रहेंगी।',
    denied: 'अपलोडर की अनुमति ज़रूरी है। दस्तावेज़ अपलोड के लिए अधिकृत खाते से साइन इन करें।',
    form: 'PDF जोड़ें',
    uploadOnly: 'आपका खाता केवल नई PDF जमा कर सकता है। समीक्षा और प्रकाशन अलग से अधिकृत व्यक्ति करेगा।',
    kind: 'दस्तावेज़ का प्रकार',
    syllabus: 'सिलेबस',
    exam: 'पिछले वर्ष का प्रश्नपत्र',
    notes: 'नोट्स',
    title: 'दस्तावेज़ का शीर्षक',
    example: 'उदाहरण: AL-501 Operating Systems · नवंबर 2023',
    rights: 'इस्तेमाल की अनुमति का संदर्भ',
    rightsHint: 'अनुमति या लाइसेंस का संदर्भ दें। पासवर्ड या निजी जानकारी न डालें।',
    source: 'आधिकारिक स्रोत का URL (वैकल्पिक)',
    pdf: 'PDF फ़ाइल',
    limit: 'केवल PDF, अधिकतम 6 MiB। सेव करने से पहले सर्वर फ़ाइल की जाँच करेगा।',
    submit: 'निजी ड्राफ़्ट सेव करें',
    pending: 'ड्राफ़्ट सेव हो रहा है…',
    success: 'निजी ड्राफ़्ट सेव हो गया। टेक्स्ट निकालना कतार में है। दस्तावेज़ प्रकाशित नहीं हुआ है।',
    invalid: 'शीर्षक, अनुमति संदर्भ (12 से 1,000 अक्षर), स्रोत लिंक और PDF जाँचें।',
    invalidPdf: '6 MiB या उससे छोटी, गैर-खाली PDF चुनें।',
    conflict:
      'यह PDF पहले से सेव हो सकती है या लंबित अपलोड अलग है। दोबारा कोशिश से पहले समीक्षक से जाँच करवाएँ।',
    unavailable: 'अपलोड की पुष्टि नहीं हुई। दोबारा कोशिश से पहले समीक्षक से जाँच करवाएँ।',
  },
} as const
