# BookFind — portfolio edition

A locally hosted book discovery application using BM25 lexical retrieval, TF-IDF similarity, review sentiment and a personal reading list. Built with React, Python and SQLite.

> **Publication status:** The repository is being initialized. The full runnable portfolio source tree has not yet been uploaded. The instructions below apply to the complete portfolio edition.

## Run locally

Python 3.8+ with SQLite; no pip installation required for the default application.

```sh
python3 -m backend.server
```
Open http://127.0.0.1:8000. The database is created automatically from 12 fictional titles in six genres and 120 synthetic reviews. These are demonstrations, not actual reader opinions or research evidence. New reviews are scored by the portable TextBlob-compatible implementation. The research-trained weighted classifier is intentionally excluded pending redistribution clearance; this edition does not offer dual-model comparison out of the box.

## Academic project context
The separate academic version used 2,150 books and 33,727 written reviews from historical Goodreads data. Its frozen 1,000-book evaluation found BM25 thematic nDCG@10 of 0.7905 versus 0.7831 for BM25 + original sentiment. Class-weighted logistic regression improved macro F1 against rating-derived sentiment proxies from 0.4081 to 0.5963. These are historical academic results, not metrics for the fictional demo. No robust full-catalog retrieval improvement was established.

## Data and permissions
The UCSD Goodreads corpus is not redistributed here. Obtain authorized access independently: https://sites.google.com/eng.ucsd.edu/ucsdbookgraph . Import utilities in the complete edition are included as reference; they require the appropriate locally obtained inputs and are not required to launch this demo. No research databases, review texts, human audit records, trained weights, or data-bearing notebook outputs are shipped. Third-party notices accompany the vendored React and sentiment lexicon. No license for original project code has been selected by its owner.

## Tests
`python3 -m unittest discover -s tests -v`
