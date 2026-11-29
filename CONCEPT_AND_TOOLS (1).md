# PeerLearn: Concept and Tools

## Project idea

- **Name:** PeerLearn
- **One line:** A platform where computer science students explain concepts they understand to their classmates.

## The problem

- Students often do not understand a topic from lectures or slides alone.
- Good explanations by classmates stay inside private chats and are lost afterwards.
- There is no single place to search, rate and ask questions about student explanations.
- Revising before exams takes a lot of time because the material is scattered.

## The solution

- An explainer writes a clear explanation of a concept, with code examples when needed.
- Classmates search by topic or subject, read the explanation and rate it from 1 to 5.
- Students ask questions under an explanation and the explainer answers.
- AI generates a short summary and a practice quiz from each explanation.
- The most viewed and top rated explanations are easy to find.
- Students bookmark explanations to revise before exams.
- An admin manages subjects, removes inappropriate content and views usage statistics.

## Target audience

- **Students:** search, read, rate, ask questions, bookmark and use the AI summary and quiz.
- **Explainers:** students who write explanations and answer questions.
- **Admins:** teaching assistants or team members who manage subjects and content.
- University students, starting with computer science courses such as Algorithms, Data Structures, Operating Systems, Databases and Networks.

## Tech stack

| Area | Tool |
|---|---|
| Language | Python |
| User interface | Streamlit |
| Database | SQLite (sqlite3 module) |
| Data analysis and charts | pandas, Streamlit charts |
| AI features | An LLM API for summaries and quizzes |
| Password security | bcrypt |
| Testing | pytest, with tests written from the Gherkin scenarios |
| Version control | Git and GitHub (branches and reviewed pull requests) |
| Editor | VS Code |
| Backlog and planning | GitHub Issues and GitHub Projects (board) |
| Diagrams | PlantUML and Mermaid |
| UI/UX design | Figma and interactive HTML mockups |
| AI coding assistant | Replit Agent or similar (vibe coding) |

## Team roles

- **AI:** summaries, quizzes and prompts.
- **Data analysis:** ratings, rankings, dashboard and database design.
- **UI/UX:** wireframes, mockups, screens and user experience.

## Project documents

- `docs/requirements.md`: roles, user stories, acceptance criteria, NFRs and MVP scope.
- `docs/diagrams/`: use case, class and state diagrams.
- `design/`: wireframes and mockups.
