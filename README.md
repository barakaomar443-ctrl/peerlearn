<div align="center">

# PeerLearn

**Learn it from a classmate who just figured it out.**

A Streamlit app where computer science students explain concepts to each other, with AI summaries and practice quizzes.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Status](https://img.shields.io/badge/Status-In_progress-F5A300)

[Requirements](docs/requirements.md) · [Concept and tools](CONCEPT_AND_TOOLS.md) · [Diagrams](docs/diagrams/) · [Design](design/) · [Project board](https://github.com/users/barakaomar443-ctrl/projects/4)

</div>

---

## Contents

- [The idea](#the-idea)
- [Features](#features)
- [Who uses it](#who-uses-it)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Team workflow](#team-workflow)
- [Roadmap](#roadmap)
- [Team](#team)

## The idea

Students often do not understand a topic from lectures or slides alone. A classmate who just learned it can explain it better, but those explanations stay in private chats and are lost afterwards.

PeerLearn gives them one place:

1. An **explainer** writes a clear explanation of a concept, with code examples.
2. **Classmates** search by topic or subject, read it, rate it and ask questions.
3. **AI** turns the explanation into a short summary and a practice quiz.
4. The **best explanations** rise to the top, ready for exam revision.

## Features

| | Feature | Priority |
|---|---|---|
| 🔐 | Register and log in with a university e-mail | Must |
| ✍️ | Post, view and search explanations | Must |
| ⭐ | Rate an explanation from 1 to 5 | Must |
| 🗂️ | Admin manages subjects | Must |
| 💬 | Ask questions, explainer answers | Should |
| 🤖 | AI summary and AI practice quiz | Should |
| 🔥 | Most viewed and top rated lists | Should |
| 🛡️ | Admin removes inappropriate content | Should |
| 📊 | Admin dashboard, bookmarks, editing | Should / Could |

<details>
<summary><b>All 15 user stories</b></summary>

| ID | Story | Priority |
|---|---|---|
| US-01 | Search explanations by topic or subject | Must |
| US-02 | Post an explanation | Must |
| US-03 | View an explanation | Must |
| US-04 | Rate an explanation | Must |
| US-05 | Ask a question under an explanation | Should |
| US-06 | Answer a question | Should |
| US-07 | Generate a summary with AI | Should |
| US-08 | Generate a practice quiz with AI | Should |
| US-09 | See most viewed and top rated topics | Should |
| US-10 | Manage subjects | Must |
| US-11 | Remove inappropriate explanations | Should |
| US-12 | Analytics dashboard for admin | Could |
| US-13 | Register and log in | Must |
| US-14 | Edit my own explanation | Should |
| US-15 | Bookmark an explanation | Could |

Each story has Gherkin acceptance criteria in its GitHub Issue. See [`docs/requirements.md`](docs/requirements.md).

</details>

## Who uses it

| Role | What they do |
|---|---|
| **Student** | Searches, reads, rates, asks questions, bookmarks and uses the AI tools |
| **Explainer** | A student who writes explanations and answers questions |
| **Admin** | Manages subjects, removes content and views statistics |

## How it works

```mermaid
flowchart LR
  E([Explainer]) -->|posts| X[Explanation]
  X -->|searched and read by| S([Student])
  S -->|rates and asks| X
  X -->|text| AI[AI service]
  AI -->|summary and quiz| S
  A([Admin]) -->|manages subjects, removes content| X
```

## Tech stack

| Area | Tool |
|---|---|
| Language | Python |
| User interface | Streamlit |
| Database | SQLite |
| Data and charts | pandas, Streamlit charts |
| AI | An LLM API |
| Security | bcrypt password hashing |
| Testing | pytest, written from the Gherkin scenarios |
| Design | Figma, PlantUML, Mermaid |

## Getting started

```bash
git clone https://github.com/barakaomar443-ctrl/peerlearn.git
cd peerlearn
pip install -r requirements.txt
streamlit run app.py
```

> The app code is being added story by story. These commands work once the first stories are merged.

Keep API keys out of Git. Put them in a `.env` file, which is already ignored by `.gitignore`.

## Team workflow

```mermaid
flowchart LR
  I[Issue] --> B[Branch] --> C[Code and tests] --> P[Pull request] --> R[Review] --> M[Merge to main]
```

- Every feature starts as a GitHub Issue with a user story and Gherkin scenarios.
- Nobody commits directly to `main`. Every change goes through a reviewed pull request.
- Commit messages follow a convention, for example `feat: add search page`.
- Cards move on the [project board](https://github.com/users/barakaomar443-ctrl/projects/4): Backlog, To Do, In Progress, Review, Done.

## Roadmap

- [x] Team repository, labels and project board
- [x] 15 user stories with acceptance criteria
- [x] Requirements document
- [x] Use case, class and state diagrams
- [x] UI mockups
- [ ] **MVP:** accounts, subjects, post, search, view and rate (US-13, 10, 02, 01, 03, 04)
- [ ] Questions and answers
- [ ] AI summary and quiz
- [ ] Top lists and admin dashboard
- [ ] Final demo

## Team

| Role | Focus |
|---|---|
| **AI** | Summaries, quizzes and prompts |
| **Data analysis** | Ratings, rankings, dashboard and database design |
| **UI/UX** | Wireframes, mockups and screens |

<div align="center">

Software Engineering course project

</div>
