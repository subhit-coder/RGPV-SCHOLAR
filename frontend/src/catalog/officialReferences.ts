import type { Labels } from './strings'

// University links only. The dashboard never fetches or rehosts these documents.
export const officialReferences = [
  {
    label: 'officialPortal',
    href: 'https://www.rgpv.ac.in/Uni/frm_ViewScheme.aspx',
  },
  {
    label: 'mechanicalReference',
    href: 'https://www.rgpv.ac.in/UC/frm_download_file.aspx?Filepath=CDN%2FPubContent%2FScheme%2FV+Sem+ME+_Sy060719034258.pdf',
  },
  {
    label: 'aimlReference',
    href: 'https://www.rgpv.ac.in/UC/frm_download_file.aspx?Filepath=CDN%2FPubContent%2FScheme%2FB+Tech+V+sem+CSE+AIML+syllabus010223052406.pdf',
  },
  {
    label: 'mcaReference',
    href: 'https://www.rgpv.ac.in/UC/frm_download_file.aspx?Filepath=CDN%2FPubContent%2FScheme%2FIII_Sem__Scheme_MCA070721115954.pdf',
  },
  {
    label: 'diplomaReference',
    href: 'https://www.rgpvdiploma.in/Academics/Curriculum.aspx',
  },
] as const satisfies readonly { label: keyof Labels; href: string }[]
