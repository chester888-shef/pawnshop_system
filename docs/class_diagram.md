# Діаграми класів

## Предметна область C++

```mermaid
classDiagram
    direction LR
    class Client
    class PledgeParams
    class Pledge {
        <<abstract>>
        +category()
        +appraise()
        +maxLoan()
        +handle(event)
    }
    class JewelryPledge
    class TechPledge
    class VehiclePledge
    class IValuationStrategy {
        <<interface>>
        +appraise(pledge)
        +loanLimitRatio()
        +loanCap()
    }
    class IState {
        <<interface>>
        +name()
        +handle(pledge, event)
    }
    class Contract {
        +principal()
        +dueDate()
        +termDays()
        +dailyRate()
        +payments()
    }
    class Payment
    class LombardCore {
        +createPledge()
        +openContract()
        +extendContract()
        +redeem()
        +redemptionAmount()
        +checkOverdue()
        +putOnSale()
        +sell()
    }
    class InterestCalculator
    class CollateralFactory
    class IInterestPolicy
    Pledge <|-- JewelryPledge
    Pledge <|-- TechPledge
    Pledge <|-- VehiclePledge
    Pledge *-- Client
    Pledge *-- PledgeParams
    Pledge *-- IValuationStrategy
    Pledge *-- IState
    Contract --> Pledge
    Contract *-- Payment
    LombardCore ..> Contract
    LombardCore *-- InterestCalculator
    LombardCore *-- CollateralFactory
    LombardCore --> IInterestPolicy
    InterestCalculator ..> Contract
```

## Сервіс і зберігання Python

```mermaid
classDiagram
    class PawnshopWindow
    class PawnshopService {
        +openContract()
        +extendContract()
        +redeem()
        +quote()
        +searchContracts()
    }
    class ContractProcess
    class StandardContractProcess
    class Repository {
        <<abstract>>
        +save(contract)
        +record(contract, operation, day)
        +get(id)
        +all()
    }
    class InMemoryRepository
    class SqliteRepository
    class PortfolioReport
    class OverdueReport
    class IncomeReport
    class LombardCore
    PawnshopWindow --> PawnshopService
    PawnshopService --> LombardCore : pybind11
    PawnshopService --> StandardContractProcess
    PawnshopService --> PortfolioReport
    PawnshopService --> OverdueReport
    PawnshopService --> IncomeReport
    ContractProcess <|-- StandardContractProcess
    Repository <|-- InMemoryRepository
    Repository <|-- SqliteRepository
    StandardContractProcess --> Repository
    PortfolioReport --> Repository
    OverdueReport --> Repository
    IncomeReport --> Repository
    SqliteRepository --> LombardCore : відновлення за датованими операціями
```

## Життєвий цикл застави

```mermaid
stateDiagram-v2
    [*] --> Accepted
    Accepted --> Extended: продовження і сплата
    Extended --> Extended: повторне продовження і сплата
    Accepted --> Redeemed: викуп
    Extended --> Redeemed: викуп
    Accepted --> Expired: фіксація прострочення
    Extended --> Expired: фіксація прострочення
    Expired --> Redeemed: викуп до виставлення
    Expired --> ForSale: виставлення
    ForSale --> Sold: продаж
    Redeemed --> [*]
    Sold --> [*]
```

Обчислення, що залежать від дати, виконує `LombardCore`. Допустимість переходу між станами визначають реалізації `IState`. Докладні діаграми патернів наведено в [patterns.md](patterns.md).
