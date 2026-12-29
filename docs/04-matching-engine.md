# Matching engine

Code: `backend/app/nlp/`. Engine version 2.2.0. The engine is a pure function: resume, job, weights and
today's date in, score and explanation out. It reads no other candidate and uses no random numbers.

## Steps

1. **Extraction** (`extraction.py`): PyMuPDF for PDF, python-docx for Word, and plain text. Pages without text
   are read with Tesseract OCR and marked, so the result asks for a check by hand. This runs in a separate
   process (`reader.py`) with a time limit.
2. **Cleaning**: broken lines, bullets, ligatures and odd spacing.
3. **Lower-casing**
4. **Tokenisation** (NLTK), keeping `c++`, `node.js` and `ci/cd` whole
5. **Stop-word removal**: NLTK's English list plus words found in nearly every resume or advert
6. **Normalisation**: skill synonyms (`k8s` → Kubernetes) and lemmas (WordNet)
7. **TF-IDF** (scikit-learn), single words and pairs, sublinear term frequency
8. **Cosine similarity**

`POST /api/v1/nlp/preprocess` shows steps 2 to 6 for any text.

Before step 3, personal details are removed (`redact.py`): name, email, phone, links, birth date, age,
gender, marital status, religion, nationality, ethnicity, disability and pronouns. The embeddings and any
LLM get the same redacted text.

## The five signals

Each gives 0 to 100, or "not assessed".

### Keywords

Cosine similarity of the TF-IDF vectors of the job and the resume.

The model is fitted on a fixed set of reference texts plus the job, not on the other resumes. If it were
fitted on the applicants, everyone's score would change with each new application.

### Meaning

Each requirement and each resume passage is turned into a vector with `all-MiniLM-L6-v2`. For every
requirement the closest passage is taken, and the similarities are averaged. Both texts are shown as
evidence: strong from 0.50, partial from 0.35.

### Skills

`0.8 × required found + 0.2 × preferred found`. If the job lists only one kind, that kind counts fully.

- **Found**: named in the resume, under any known synonym. Counts fully when a role, project or certificate mentions it, and 70% when it is only in a list. The explanation says which skills are only listed.
- **Implied**: a specific skill counts fully as the broader one. AWS Lambda shows AWS, but AWS does not show AWS Lambda. The list is in `data/implied_skills.txt`.
- **Related**: a similar skill earns 40%, such as MySQL for PostgreSQL. It is still listed as not found. The list is in `data/related_skills.txt`.

"Not found" means the resume does not mention it. The person may still have the skill.

### Experience

`0.6 × years + 0.4 × most relevant role`

- Years are those in relevant roles, divided by the minimum, at most 1. Overlapping jobs are counted once.
- A role's relevance is half title similarity and half job skills used in it. From 0.45, its years count.
- More years than needed never lower the score, because that would work against older people.
- For jobs asking for a year or less, projects count too.
- If roles have no dates, a total stated in the resume is used. Without one, the signal is not assessed.

### Education

`0.6 × level + 0.4 × field`. Level: met or higher 1, one step below 0.5, further below 0.2. Field: exact 1,
related 0.8, unknown 0.5, different 0.25. If the job asks for nothing, the signal is not assessed.

## Overall score

`overall = Σ (weight ÷ sum of usable weights) × signal`

Signals that were not assessed drop out, and the others share their weight. The result page shows the
weights really used. Weights come from the job, else from the recruiter's settings, else from the platform.

Equal scores share a rank.

## Scaling the similarities

Raw similarities use only part of the range from 0 to 1: two texts written by different people rarely pass
0.6. They are stretched to 0 to 100 between two bounds.

| Signal | 0 points at | 100 points at |
|---|---|---|
| Keywords | 0.02 | 0.50 |
| Meaning | 0.20 | 0.55 |

The bounds were chosen by looking at the 13 sample resumes and 4 sample jobs. Measured values, as
keyword similarity / mean similarity of meaning → overall score with the default weights. Bold marks the job in
a person's own field:

| Resume | Senior Backend Engineer | Frontend Developer | Data Analyst | Digital Marketing Specialist |
|---|---|---|---|---|
| Amara Okafor, backend | **0.54 / 0.54 → 96.5** | 0.04 / 0.26 → 9.2 | 0.07 / 0.25 → 24.9 | 0.01 / 0.25 → 10.7 |
| Ethan Brooks, backend (scan) | **0.31 / 0.40 → 71.4** | 0.02 / 0.20 → 3.8 | 0.03 / 0.17 → 20.6 | 0.04 / 0.25 → 11.5 |
| Lucas Ferreira, Java | **0.14 / 0.44 → 56.6** | 0.04 / 0.32 → 14.0 | 0.05 / 0.27 → 20.8 | 0.01 / 0.18 → 7.7 |
| Omar Haddad, DevOps | **0.17 / 0.36 → 55.2** | 0.04 / 0.16 → 2.1 | 0.05 / 0.26 → 15.6 | 0.00 / 0.19 → 8.9 |
| Tomasz Kowalski, Python (no dates) | **0.24 / 0.35 → 42.8** | 0.08 / 0.17 → 5.8 | 0.10 / 0.21 → 17.7 | 0.02 / 0.21 → 2.4 |
| Daniel Reyes, frontend | 0.08 / 0.31 → 31.0 | **0.36 / 0.44 → 80.7** | 0.02 / 0.23 → 17.3 | 0.03 / 0.24 → 10.7 |
| Priya Nair, frontend | 0.02 / 0.21 → 13.7 | **0.58 / 0.40 → 70.1** | 0.02 / 0.18 → 10.1 | 0.00 / 0.20 → 8.4 |
| Fatima Siddiqui, data | 0.07 / 0.25 → 16.8 | 0.01 / 0.13 → 0.0 | **0.47 / 0.39 → 81.8** | 0.01 / 0.28 → 14.7 |
| Mei Lin Zhou, data | 0.08 / 0.26 → 22.4 | 0.05 / 0.16 → 1.1 | **0.38 / 0.39 → 75.8** | 0.02 / 0.28 → 13.6 |
| Hannah Schmidt, marketing | 0.01 / 0.19 → 8.8 | 0.01 / 0.15 → 1.3 | 0.05 / 0.18 → 11.2 | **0.62 / 0.60 → 96.8** |
| Sofia Rossi, product design | 0.05 / 0.20 → 11.0 | 0.20 / 0.29 → 25.8 | 0.05 / 0.27 → 14.5 | 0.01 / 0.23 → 10.7 |
| Samuel Wright, unrelated | 0.03 / 0.15 → 7.6 | 0.00 / 0.09 → 0.0 | 0.03 / 0.19 → 17.8 | 0.03 / 0.17 → 8.3 |
| Grace Mbeki, human resources | 0.01 / 0.19 → 6.0 | 0.03 / 0.09 → 0.3 | 0.02 / 0.21 → 9.6 | 0.02 / 0.24 → 7.2 |

Calculated by version 2.2.0 with its date set to 1 December 2026. This is a small, invented set in English. It shows
that the engine separates fields sensibly, not that it predicts how well someone will do a job. Before you
rely on it, compare its order with your own judgement on real applications, and adjust the weights or bounds.

## Measured ranking quality

`python -m evaluation.ranking` in `backend/` repeats this. The data is in `evaluation/dataset.py`, and the saved result
in `evaluation/results.json`.

**Data.** 10 jobs in different fields and 60 invented resumes. A person has a hand-written grade for the
job they fit, from 1 (related, but not suitable now) to 3 (meets the requirements), and 0 for the other jobs unless noted. For each job there are six related people: one who uses the advert's words,
one who does the same work in other words, a partial match, one who only lists the right skills, one from a neighbouring
field and a junior.

**Measures.** nDCG@6 rewards the best people at the top. MAP rewards finding all suitable people early. Pair accuracy
is the share of pairs with different grades that come out in the right order. All are 1 at best.

| Method | nDCG@6 (95% interval) | MAP | Pair accuracy |
|---|---|---|---|
| Plain TF-IDF, fitted on these resumes | 0.929 (0.92 to 0.94) | 0.940 | 0.818 |
| Keywords (TF-IDF fitted on the fixed corpus) | 0.926 (0.91 to 0.94) | 0.922 | 0.806 |
| One embedding per document | 0.947 (0.93 to 0.96) | 0.984 | 0.916 |
| Meaning (embeddings per passage) | 0.949 (0.94 to 0.96) | 0.980 | 0.909 |
| Skills | 0.896 (0.86 to 0.93) | 0.851 | 0.763 |
| Keywords and meaning, equal weights | 0.924 (0.90 to 0.95) | 0.946 | 0.845 |
| **All five signals, default weights** | 0.943 (0.93 to 0.96) | 0.959 | 0.889 |
| All but keywords | 0.942 (0.92 to 0.96) | 0.954 | 0.881 |
| All but meaning | 0.937 (0.92 to 0.95) | 0.951 | 0.876 |
| All but skills | 0.939 (0.91 to 0.96) | 0.982 | 0.899 |
| All but experience | 0.932 (0.91 to 0.95) | 0.938 | 0.858 |
| All but education | 0.941 (0.93 to 0.96) | 0.959 | 0.883 |

**What follows from it**

- Meaning ranks better than keywords: +0.023 nDCG@6, p = 0.014 in an exact permutation test over the ten jobs.
- All five signals together are not better than meaning alone (−0.006, p = 0.44), nor clearly better than keywords alone (+0.018, p = 0.07).
- Leaving out keywords changes nothing measurable (p = 1.0). They stay, with a small weight, because they show exact terms in the explanation.
- The default weights were not changed. No other choice was clearly better, and tuning them on 60 invented resumes would fit the author's habits.
- TF-IDF was therefore kept next to embeddings, not replaced. The parts beyond meaning are there to explain a score and to let a recruiter decide what counts.

**The 70% for a skill that is only listed** was chosen on five jobs (0.7 and 0.8 did equally well) and then checked on the
other five. `python -m evaluation.skill_credit` repeats it.

**What it cannot show.** The set is small. One author wrote the resumes, the grades and the engine changes, and had seen
results on all ten jobs before. Real applications are messier. Use it to compare methods, not as an accuracy figure.

## Measured reading quality

`python -m evaluation.parsing` writes the same 60 people in six text layouts and compares what is read with what was written.
Before the fixes in 2.2, on the first three layouts: job title 94%, employer 63%, bullets per job 69%, degree and institution 82%.
After them every field is read correctly in those layouts and in three further ones that were added later and measured once.
In the 13 sample files one institution of 12 lacks its town.

These texts are invented and tidy, by the same author as the parser. Expect worse results on real resumes, and check the fields
marked as uncertain.

## Speed

`python -m evaluation.benchmark --people 1000` fills a database of its own with 1,000 people and measures, in the API
process, one request at a time. Median times on a Windows 11 laptop with 12 logical cores:

| What | Time |
|---|---|
| Extract the text of a PDF / Word file / one scanned page | 10 ms / 28 ms / 1.3 s |
| Find name, roles, education and skills | 21 ms |
| Score 1,000 people against one job | 14.6 s, 15 ms each |
| Ranking page, plain / with three filters | 113 ms / 177 ms |
| Search by name / by meaning | 216 ms / 82 ms |
| Dashboard / analytics | 86 ms / 152 ms |
| Compare one person with 25 jobs | 728 ms |

The 1,000 people are 60 invented resumes repeated under new names. Many users at once were not measured.

## When a result asks for a check by hand

Text came from a scan, a section or contact details were not found, roles have no dates, a detail was read
with low confidence, or keywords and meaning differ by 50 points or more.

## Limits

- English only. The skill list, stop words, headings and embedding model all assume it.
- The skill list has about 370 entries and leans towards software, data, marketing and office work. A skill outside it is found only when written the same way as in the job.
- Unusual layouts, such as text in several boxes, can be read in the wrong order. Corrections by hand fix this and update the scores.
- Redaction is rule-based. A detail written in an unexpected way can remain, and gaps, addresses or clubs can hint at personal traits. Review results across groups, as your local law requires.
- The embedding model learned from public web text and carries its habits. This is one reason why every score shows its evidence and why only people decide.

## Changing the engine

Raise `ENGINE_VERSION` in `matching.py` when scores change. Older results are then marked "out of date"
until the screening runs again. The tests in `backend/tests/test_matching.py` check the order of the sample
resumes, that scores repeat, and that personal details have no effect.
