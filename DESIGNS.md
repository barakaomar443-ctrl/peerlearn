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
  E([Explainer]) --- UC9(Post Explanation)
  E --- UC10(Edit Explanation)
  E --- UC11(Answer Question)
  E -. is a .-> S
  A([Admin]) --- UC12(Manage Subjects)
  A --- UC13(Remove Explanation)
  A --- UC14(View Statistics Dashboard)
  UC2 -. include .-> UC15(Verify Login)
  UC9 -. include .-> UC15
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
    +averageRating() double
  }
  class Question {
    -int questionId
    -String text
    -String answer
  }
  class Rating {
    -int value
  }
  Subject "1" o-- "0..*" Explanation : contains
  User "1" --> "0..*" Explanation : writes
  User "1" --> "0..*" Rating : gives
  User "1" --> "0..*" Question : asks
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
  Answered --> [*]
```
