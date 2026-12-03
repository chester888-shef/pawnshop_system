#pragma once
#include "pledge.hpp"
#include <cstdint>
#include <vector>

// Dates cross the language boundary as Python date.toordinal() values.
inline constexpr int maxDateOrdinal = 3652059;
inline constexpr std::int64_t rateScale = 1000000;

inline std::int64_t rateUnits(double rate) {
    fraction(rate, "Rate must be between 0 and 100 percent");
    const double scaled = rate * rateScale;
    const auto units = std::llround(scaled);
    if (std::abs(scaled - units) > 1e-7)
        throw std::invalid_argument("Rate supports up to four decimal places in percent");
    return units;
}

class Payment {
    int date_;
    double interest_, penalty_;
public:
    Payment(int date, double interest, double penalty) : date_(date), interest_(interest), penalty_(penalty) {}
    int date() const { return date_; }
    double interest() const { return interest_; }
    double penalty() const { return penalty_; }
};

class LombardCore;
class Contract {
    int id_, issuedOn_, periodStart_, dueDate_, lastOperation_;
    int termDays_, graceDays_;
    std::int64_t principalCents_, dailyRate_, penaltyRate_;
    std::shared_ptr<Pledge> pledge_;
    std::vector<Payment> payments_;

    friend class LombardCore;
    void settle(Payment payment, Event event) {
        payments_.push_back(payment);
        try {
            pledge_->handle(event);
        } catch (...) {
            payments_.pop_back();
            throw;
        }
        lastOperation_ = payment.date();
    }
    void setPeriod(int start, int due) { periodStart_ = start; dueDate_ = due; }
    void transition(Event event, int date) {
        pledge_->handle(event);
        lastOperation_ = date;
    }

public:
    Contract(int id, std::shared_ptr<Pledge> pledge, double principal, int issuedOn, int termDays,
             double dailyRate, int graceDays, double penaltyRate)
        : id_(id), issuedOn_(issuedOn), periodStart_(issuedOn), dueDate_(0), lastOperation_(issuedOn),
          termDays_(termDays), graceDays_(graceDays), principalCents_(0), dailyRate_(rateUnits(dailyRate)),
          penaltyRate_(rateUnits(penaltyRate)), pledge_(std::move(pledge)) {
        if (!pledge_ || id <= 0 || graceDays < 0 || termDays < 1 || termDays >= maxDateOrdinal ||
            issuedOn < 1 || issuedOn > maxDateOrdinal - termDays)
            throw std::invalid_argument("Invalid contract parameters");
        positive(principal, "Invalid principal");
        if (principal > pledge_->maxLoan()) throw std::invalid_argument("Loan limit exceeded");
        principalCents_ = std::llround(principal * 100);
        if (principalCents_ < 1 || std::abs(principal * 100 - principalCents_) > 1e-7)
            throw std::invalid_argument("Principal must be entered in hryvnias and kopecks");
        dueDate_ = issuedOn + termDays;
    }
    int id() const { return id_; }
    int issuedOn() const { return issuedOn_; }
    int periodStart() const { return periodStart_; }
    int dueDate() const { return dueDate_; }
    int lastOperation() const { return lastOperation_; }
    int termDays() const { return termDays_; }
    int graceDays() const { return graceDays_; }
    std::int64_t principalCents() const { return principalCents_; }
    double principal() const { return principalCents_ / 100.0; }
    std::int64_t dailyRateUnits() const { return dailyRate_; }
    std::int64_t penaltyRateUnits() const { return penaltyRate_; }
    double dailyRate() const { return static_cast<double>(dailyRate_) / rateScale; }
    double penaltyRate() const { return static_cast<double>(penaltyRate_) / rateScale; }
    std::shared_ptr<Pledge> pledge() const { return pledge_; }
    const std::vector<Payment>& payments() const { return payments_; }
};

class IInterestPolicy {
public:
    virtual ~IInterestPolicy() = default;
    virtual int graceDays() const = 0;
    virtual int termDays() const = 0;
    virtual double dailyRate() const = 0;
    virtual double penaltyRate() const = 0;
};

class StandardInterestPolicy : public IInterestPolicy {
public:
    int graceDays() const override { return 7; }
    int termDays() const override { return 30; }
    double dailyRate() const override { return 0.03 / 30; }
    double penaltyRate() const override { return 0.005; }
};

class InterestCalculator {
    static int elapsed(const Contract& contract, int date) {
        if (date < contract.periodStart() || date > maxDateOrdinal)
            throw std::invalid_argument("Date is outside the current contract period");
        return date - contract.periodStart();
    }
    static std::int64_t charge(std::int64_t principal, std::int64_t rate, int days) {
        const auto daily = principal * rate;
        // Split the product before multiplying by days to stay within int64.
        return (daily / rateScale) * days +
            ((daily % rateScale) * days + rateScale / 2) / rateScale;
    }
public:
    std::int64_t interestCents(const Contract& contract, int date) const {
        const int days = elapsed(contract, date);
        return days <= contract.graceDays() ? 0 : charge(contract.principalCents(), contract.dailyRateUnits(), days);
    }
    std::int64_t penaltyCents(const Contract& contract, int date) const {
        elapsed(contract, date);
        const int daysLate = std::max(0, date - contract.dueDate());
        return std::min(charge(contract.principalCents(), contract.penaltyRateUnits(), daysLate),
                        contract.principalCents());
    }
    double redemptionAmount(const Contract& contract, int date) const {
        return (contract.principalCents() + interestCents(contract, date) + penaltyCents(contract, date)) / 100.0;
    }
};

class LombardCore {
    CollateralFactory factory_;
    std::shared_ptr<IInterestPolicy> policy_;
    InterestCalculator calculator_;

    static void validateOperationDate(const Contract& contract, int date) {
        if (date < contract.lastOperation() || date > maxDateOrdinal)
            throw std::invalid_argument("Invalid operation date");
    }
    static bool active(const Contract& contract) {
        const auto state = contract.pledge()->state();
        return state == "Accepted" || state == "Extended";
    }
    static void requireRedeemable(const Contract& contract) {
        if (!active(contract) && contract.pledge()->state() != "Expired")
            throw InvalidTransitionError("Contract cannot be redeemed");
    }
public:
    explicit LombardCore(std::shared_ptr<IInterestPolicy> policy = std::make_shared<StandardInterestPolicy>(),
                         CollateralFactory factory = {})
        : factory_(std::move(factory)), policy_(std::move(policy)) {
        if (!policy_) throw std::invalid_argument("Null interest policy");
    }
    int defaultTermDays() const { return policy_->termDays(); }
    double defaultDailyRate() const { return policy_->dailyRate(); }

    std::shared_ptr<Pledge> createPledge(const std::string& category, int id, const Client& client, const PledgeParams& params) const {
        return factory_.create(category, id, client, params);
    }

    std::shared_ptr<Contract> openContract(int id, std::shared_ptr<Pledge> pledge, double principal, int date,
                                           int termDays = 0, double dailyRate = -1) const {
        return issueContract(id, std::move(pledge), principal, date,
            termDays == 0 ? policy_->termDays() : termDays, dailyRate == -1 ? policy_->dailyRate() : dailyRate,
            policy_->graceDays(), policy_->penaltyRate());
    }

    std::shared_ptr<Contract> issueContract(int id, std::shared_ptr<Pledge> pledge, double principal, int date,
                                            int termDays, double dailyRate, int graceDays, double penaltyRate) const {
        if (!pledge || pledge->state() != "Accepted" || pledge->hasContract())
            throw std::invalid_argument("Pledge is not available for a new contract");
        auto contract = std::make_shared<Contract>(id, pledge, principal, date, termDays, dailyRate, graceDays, penaltyRate);
        pledge->assignContract();
        return contract;
    }
    double accruedInterest(const Contract& contract, int date) const { return calculator_.interestCents(contract, date) / 100.0; }
    double penalty(const Contract& contract, int date) const { return calculator_.penaltyCents(contract, date) / 100.0; }
    double redemptionAmount(const Contract& contract, int date) const {
        requireRedeemable(contract);
        return calculator_.redemptionAmount(contract, date);
    }
    double extendContract(Contract& contract, int date) const {
        validateOperationDate(contract, date);
        if (!active(contract) || date > contract.dueDate())
            throw InvalidTransitionError("Only active contracts within their term can be extended");
        if (date > maxDateOrdinal - contract.termDays())
            throw std::invalid_argument("Extension exceeds the supported date range");
        const double interest = accruedInterest(contract, date);
        contract.settle({date, interest, 0}, Event::extend);
        contract.setPeriod(date, date + contract.termDays());
        return interest;
    }
    double redeem(Contract& contract, int date) const {
        validateOperationDate(contract, date);
        requireRedeemable(contract);
        const double total = calculator_.redemptionAmount(contract, date);
        contract.settle({date, accruedInterest(contract, date), penalty(contract, date)}, Event::redeem);
        return total;
    }
    bool checkOverdue(Contract& contract, int date) const {
        validateOperationDate(contract, date);
        if (!active(contract) || date <= contract.dueDate()) return false;
        contract.transition(Event::expire, date);
        return true;
    }
    void putOnSale(Contract& contract, int date) const {
        validateOperationDate(contract, date);
        contract.transition(Event::putOnSale, date);
    }
    void sell(Contract& contract, int date) const {
        validateOperationDate(contract, date);
        contract.transition(Event::sell, date);
    }
    void handle(Pledge& pledge, Event event) const { pledge.handle(event); }
};
