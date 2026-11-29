# Designs

المصدر الأصلي: ملفات PlantUML في نفس الفولدر (`use-case.puml`, `class-diagram.puml`, `state-diagram.puml`).
الرسومات تحت بتظهر مباشرة على GitHub.

## Use Case Diagram
```mermaid
flowchart LR
  S([Student]) --- UC1(Register / Log in)
  S --- UC2(Search Explanations)
  S --- UC3(View Explanation)
  S --- UC4(Rate Explanation)
  S --- UC5(Ask Question)
  S --- UC6(Bookmark Explanation)
  S --- UC7(Get AI Summary)
  S --- UC8(Get AI Quiz)
  S --- UC16(View Top Explanations)
  E([Explainer]) --- UC9(Post Explanation)
  E --- UC10(Edit Explanation)
  E --- UC11(Answer Question)
  E -. is a .-> S
  A([Admin]) --- UC1
  A --- UC12(Manage Subjects)
  A --- UC13(Remove Explanation)
  A --- UC14(View Statistics Dashboard)
  UC4 -. include .-> UC15(Verify Login)
  UC5 -. include .-> UC15
  UC6 -. include .-> UC15
  UC9 -. include .-> UC15
  UC10 -. include .-> UC15
  UC11 -. include .-> UC15
  UC4 -. extend .-> UC3
  UC5 -. extend .-> UC3
  UC7 -. extend .-> UC3
  UC8 -. extend .-> UC3
  UC7 --- AI([AI Service])
  UC8 --- AI
```

## Class Diagram
```mermaid
classDiagram
  class User {
    -int userId
    -String email
    -String passwordHash
    -String role
    +login(password) boolean
  }
  class Subject {
    -int subjectId
    -String name
  }
  class Explanation {
    -int explanationId
    -String title
    -String text
    -int views
    -String status
    -String summary
    +averageRating() double
    +incrementViews()
    +remove()
  }
  class Question {
    -int questionId
    -String text
    -String answer
    -String status
    +submitAnswer(text)
  }
  class Rating {
    -int value
  }
  Subject "1" o-- "0..*" Explanation : contains
  User "1" --> "0..*" Explanation : writes
  User "1" --> "0..*" Rating : gives
  User "1" --> "0..*" Question : asks
  User "0..*" -- "0..*" Explanation : bookmarks
  Explanation "1" *-- "0..*" Question : has
  Explanation "1" *-- "0..*" Rating : has
```

## State Diagrams
### Explanation
```mermaid
stateDiagram-v2
  [*] --> Published : explainer posts
  Published --> Published : explainer edits
  Published --> Removed : admin removes
  Removed --> [*]
```
### Question
```mermaid
stateDiagram-v2
  [*] --> Open : student asks
  Open --> Answered : explainer answers
  Answered --> Answered : explainer edits answer
  Answered --> [*]
```
