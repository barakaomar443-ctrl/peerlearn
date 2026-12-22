# Designs

المصدر الأصلي: ملفات PlantUML في نفس الفولدر (`use-case.puml`, `class-diagram.puml`, `state-diagram.puml`).
الرسومات تحت بتظهر مباشرة على GitHub.

## Use Case Diagram
```mermaid
flowchart LR
  U([User])
  U --- UC1(Register / Log in)
  U --- UC2(Search Explanations)
  U --- UC3(View Explanation)
  U --- UC5(Comment on Explanation)
  U --- UC6(Bookmark Explanation)
  U --- UC7(Get AI Summary)
  U --- UC8(Get AI Quiz)
  U --- UC11(Reply to Comment)
  U --- UC16(View Top Explanations)
  U --- UC17(Join Study Group)
  U --- UC18(Calculate GPA)
  S([Student]) -. is a .-> U
  S --- UC4(Rate Explanation)
  E([Explainer]) -. is a .-> U
  E --- UC9(Post Explanation)
  E --- UC10(Edit Explanation)
  AD([Advisor]) -. is a .-> U
  AD --- UC9
  AD --- UC10
  A([Admin]) -. is a .-> U
  A --- UC9
  A --- UC10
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
    -String description
    -String content
    -int views
    +averageRating() double
    +incrementViews()
    +delete()
  }
  class Comment {
    -int commentId
    -String body
    -int parentId
  }
  class Rating {
    -int value
  }
  class StudyGroup
  class GroupMessage
  class GpaTerm
  class GpaCourse
  Subject "1" o-- "0..*" Explanation : contains
  User "1" --> "0..*" Explanation : writes
  User "1" --> "0..*" Rating : gives
  User "1" --> "0..*" Comment : writes
  User "0..*" -- "0..*" Explanation : bookmarks
  Explanation "1" *-- "0..*" Comment : has
  Explanation "1" *-- "0..*" Rating : has
  Comment "0..1" --> "0..*" Comment : replies
  User "0..*" -- "0..*" StudyGroup : joins
  StudyGroup "1" *-- "0..*" GroupMessage : has
  User "1" --> "0..*" GpaTerm : records
  GpaTerm "1" *-- "0..*" GpaCourse : contains
```

## State Diagrams
### Explanation
```mermaid
stateDiagram-v2
  [*] --> Published : explainer posts
  Published --> Published : explainer edits
  Published --> [*] : author or admin deletes
```

## Sequence Diagrams

### Login
```mermaid
sequenceDiagram
  actor U as User
  participant P as Login Page
  participant A as auth_service
  participant DB as Database
  U->>P: username/email + password
  P->>A: login_user()
  A->>DB: find user
  DB-->>A: user row
  alt valid password
    A-->>P: user
    P-->>U: Dashboard
  else wrong credentials
    A-->>P: error
    P-->>U: show error
  end
```

### Post Explanation
```mermaid
sequenceDiagram
  actor E as Explainer
  participant P as Explanations Page
  participant S as explanation_service
  participant DB as Database
  E->>P: subject, title, description, content
  P->>S: create_explanation()
  alt valid data and allowed role
    S->>DB: INSERT explanation
    S-->>P: explanation
  else invalid
    S-->>P: error message
  end
```

### Rate Explanation
```mermaid
sequenceDiagram
  actor St as Student
  participant P as Explanations Page
  participant R as rating_service
  participant DB as Database
  participant Ev as events
  participant N as notification_service
  St->>P: choose 1 to 5
  P->>R: rate_explanation()
  R->>DB: check author
  alt allowed
    R->>DB: INSERT or UPDATE rating
    R->>Ev: publish rated
    Ev->>N: notify author
    R-->>P: success
  else own explanation or invalid
    R-->>P: error message
  end
```
