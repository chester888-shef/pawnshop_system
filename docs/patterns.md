# Патерни проєктування GoF

## Strategy · поведінковий

Оцінка залежить від категорії. `Pledge` делегує обчислення, коефіцієнт позики та ліміт об’єкту `IValuationStrategy`. Формули ізольовані від договору, сервісу та вікна. Додавання категорії також потребує опису її полів у GUI.

```mermaid
classDiagram
    Pledge *-- IValuationStrategy
    IValuationStrategy <|.. JewelryValuation
    IValuationStrategy <|.. TechValuation
    IValuationStrategy <|.. VehicleValuation
```

## State · поведінковий

Дозволені операції змінюються протягом життя застави. `Pledge` передає подію поточному `IState`. Об’єкт стану створює наступний стан або відхиляє подію. Правила дат і платежів належать до рівня договору у фасаді ядра.

```mermaid
classDiagram
    Pledge *-- IState
    IState <|.. Accepted
    IState <|.. Extended
    IState <|.. Expired
    IState <|.. ForSale
    IState <|.. Redeemed
    IState <|.. Sold
```

## Factory Method · породжувальний

Сценарію оформлення потрібна застава вибраної категорії. `CollateralFactory` за кодом знаходить творця. `JewelryCreator`, `TechCreator` і `VehicleCreator` перевизначають фабричний метод `PledgeCreator::create` та обирають конкретний клас продукту.

```mermaid
classDiagram
    CollateralFactory o-- PledgeCreator
    PledgeCreator <|-- JewelryCreator
    PledgeCreator <|-- TechCreator
    PledgeCreator <|-- VehicleCreator
    JewelryCreator ..> JewelryPledge : створює
    TechCreator ..> TechPledge : створює
    VehicleCreator ..> VehiclePledge : створює
    Pledge <|-- JewelryPledge
    Pledge <|-- TechPledge
    Pledge <|-- VehiclePledge
```

## Facade · структурний

Python викликає `LombardCore` через pybind11, а вікно викликає `PawnshopService`. Перша межа приховує фабрику, формули й об’єкти станів, друга — послідовність роботи зі сховищем, рольові перевірки та складання звітів.

```mermaid
classDiagram
    PawnshopWindow --> PawnshopService
    PawnshopService --> LombardCore : pybind11
    PawnshopService --> Repository
    LombardCore *-- CollateralFactory
    LombardCore *-- InterestCalculator
```

## Template Method · поведінковий

`ContractProcess.run` задає послідовність «перевірка → оцінка → оформлення → збереження». `StandardContractProcess` реалізує кроки через C++ і репозиторій. Атомарну межу задає `PawnshopService.openContract`.

```mermaid
classDiagram
    class ContractProcess {
        <<abstract>>
        +run()
        +validate()
        +appraise()
        +issue()
        +save()
    }
    ContractProcess <|-- StandardContractProcess
    StandardContractProcess --> LombardCore
    StandardContractProcess --> Repository
```

`Repository` є патерном доступу до даних за Фаулером.
