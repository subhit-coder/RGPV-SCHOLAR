# Across-program catalog coverage

Use the [official Scheme/Syllabus portal](https://www.rgpv.ac.in/Uni/frm_ViewScheme.aspx) to define discovery scope. The [reference inventory](../backend/pilots/rgpv-program-inventory.json) records the program-filter labels observed there. These labels include alternative schemes, legacy and part-time records, and entrance materials; they are not confirmation of current admissions or suitable as course records on their own.

The only seeded catalog content is B.Tech reference metadata. The inventory does not import PDFs, syllabus units, test questions, or embeddings; it must not be exposed as if those materials exist. B.Tech entries already use more than one scheme. Other entries include engineering and technology, architecture/design/planning, pharmacy, computing applications, management, diploma and research. The [official ordinances](https://www.rgpv.ac.in/AboutRGTU/frm_ViewOrdinance.aspx) are a separate check on program, regulation, duration and applicability.

## When the student catalog is empty

The dashboard offers a small set of links to the university's pages and original PDFs while no app syllabi are published. The links are curated examples, not database entries or coverage claims. They are never downloaded, indexed, or displayed as papers by the application. Before adding a link, verify the official HTTPS host and the document's program, scheme, and term, and distinguish an exam scheme from a syllabus.

## Data model for the next import

1. Add stable program IDs and documented scheme editions. Represent accepting cohorts or effective periods under the scheme. Keep the current IDs valid and map existing versions to their verified B.Tech schemes without relabeling the original source.
2. Model branch/specialization as part of a program or a shared set of offerings. Scope a printed subject code to the program, branch, scheme and term; a short label or bare code is not a primary identifier. Keep the printed code in citations.
3. Derive allowed terms from the specific program/scheme. The database currently caps semesters at eight, so the five-year B.Arch ordinance demonstrates why that upper bound cannot be universal. Do not invent semester rows for entries organized by stages or exams instead.
4. Add program and scheme to the selector and to tutor/PYQ/retrieval scope before opening cross-program catalogs to students. Confirm every paper against its printed masthead and record a separate relation to the specific official version. Do not let search cross another scheme by default.
5. Keep a source coverage record per program, scheme, term and subject. Compare official scheme and syllabus, preserve disagreements and missing records, record reuse permission for original documents, and require independent review before indexing or publication. Show gaps plainly rather than offering synthetic papers or presenting general model knowledge as a university source.

Acceptance cases: same printed code with two course titles; a five-year program; a shared paper mapped to multiple verified offerings; a draft that remains invisible to students; and a query that never retrieves from another program when the user selected a specific one.
