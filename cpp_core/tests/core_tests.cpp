// Native unit tests of the C++ core, run by CTest without Python.
#include <cmath>
#include <functional>
#include <iostream>
#include <map>
#include <string>
#include <vector>
#include "core.hpp"

namespace {
int failures = 0;

void check(bool condition, const std::string& name) {
    if (!condition) {
        ++failures;
        std::cerr << "FAIL: " << name << '\n';
    }
}

bool near(double actual, double expected) { return std::abs(actual - expected) < 1e-9; }

template <typename Error>
bool throws(const std::function<void()>& action) {
    try {
        action();
    } catch (const Error&) {
        return true;
    } catch (...) {
        return false;
    }
    return false;
}

const Client client{1, "Test client", "TEST-1", "test"};
constexpr int day0 = 739921;  // date(2026, 11, 1).toordinal()

PledgeParams jewelryParams() {
    PledgeParams params;
    params.set_weightG(5.2);
    params.set_fineness(585);
    params.set_pricePerGram(70);
    return params;
}

void appraisalAndLimits(const LombardCore& core) {
    auto ring = core.createPledge("jewelry", 1, client, jewelryParams());
    check(near(ring->appraise(), 212.94), "jewelry appraisal");
    check(near(ring->maxLoan(), 106.47), "jewelry limit is rounded down to kopecks");

    PledgeParams tech;
    tech.set_marketPrice(10000);
    tech.set_condition(0.55);
    tech.set_wear(0.1);
    auto laptop = core.createPledge("tech", 2, client, tech);
    check(near(laptop->appraise(), 4950) && near(laptop->maxLoan(), 1980), "tech appraisal and limit");

    PledgeParams car;
    car.set_marketPrice(400000);
    car.set_annualWear(0.1);
    car.set_manufactureYear(2024);
    car.set_valuationYear(2026);
    auto vehicle = core.createPledge("vehicle", 3, client, car);
    check(near(vehicle->appraise(), 320000) && near(vehicle->maxLoan(), 128000), "vehicle appraisal and limit");
    car.set_manufactureYear(2014);
    check(near(core.createPledge("vehicle", 4, client, car)->appraise(), 0), "vehicle appraisal is not negative");

    PledgeParams gold = jewelryParams();
    gold.set_weightG(1000);
    gold.set_pricePerGram(7000);
    check(near(core.createPledge("jewelry", 5, client, gold)->maxLoan(), 50000), "jewelry absolute cap");
}

void invalidInput(const LombardCore& core) {
    PledgeParams params = jewelryParams();
    params.set_fineness(1001);
    check(throws<std::invalid_argument>([&] { core.createPledge("jewelry", 1, client, params); }),
          "fineness above 1000 is rejected");
    check(throws<std::invalid_argument>([&] { core.createPledge("furniture", 1, client, jewelryParams()); }),
          "unknown category is rejected");
    PledgeParams tech;
    tech.set_marketPrice(100);
    tech.set_condition(0.8);
    check(throws<std::invalid_argument>([&] { core.createPledge("tech", 1, client, tech); }),
          "unknown tech condition is rejected");
    auto ring = core.createPledge("jewelry", 1, client, jewelryParams());
    check(throws<std::invalid_argument>([&] { core.openContract(1, ring, 106.48, day0); }),
          "principal above the limit is rejected");
    check(throws<std::invalid_argument>([&] { core.openContract(1, ring, 10.001, day0); }),
          "fractions of a kopeck are rejected");
    check(!ring->hasContract(), "rejected contract does not reserve the pledge");
    PledgeParams car;
    car.set_marketPrice(400000);
    car.set_annualWear(0.1);
    car.set_manufactureYear(2027);
    car.set_valuationYear(2026);
    check(throws<std::invalid_argument>([&] { core.createPledge("vehicle", 2, client, car); }),
          "manufacture year after the valuation year is rejected");
    car.set_manufactureYear(0);
    check(throws<std::invalid_argument>([&] { core.createPledge("vehicle", 2, client, car); }),
          "missing manufacture year is rejected");
}

// Every state receives every event: allowed pairs move on, the rest keep the state.
void stateEventMatrix(const LombardCore& core) {
    const std::map<std::string, std::vector<Event>> paths{
        {"Accepted", {}}, {"Extended", {Event::extend}}, {"Redeemed", {Event::redeem}},
        {"Expired", {Event::expire}}, {"ForSale", {Event::expire, Event::putOnSale}},
        {"Sold", {Event::expire, Event::putOnSale, Event::sell}},
    };
    const std::map<std::string, std::map<Event, std::string>> allowed{
        {"Accepted", {{Event::extend, "Extended"}, {Event::redeem, "Redeemed"}, {Event::expire, "Expired"}}},
        {"Extended", {{Event::extend, "Extended"}, {Event::redeem, "Redeemed"}, {Event::expire, "Expired"}}},
        {"Expired", {{Event::redeem, "Redeemed"}, {Event::putOnSale, "ForSale"}}},
        {"ForSale", {{Event::sell, "Sold"}}}, {"Redeemed", {}}, {"Sold", {}},
    };
    const Event events[] = {Event::extend, Event::redeem, Event::expire, Event::putOnSale, Event::sell};
    int checked = 0;
    for (const auto& [state, path] : paths) {
        for (const Event event : events) {
            auto pledge = core.createPledge("jewelry", 1, client, jewelryParams());
            for (const Event step : path) pledge->handle(step);
            const auto& rules = allowed.at(state);
            const auto next = rules.find(event);
            if (next != rules.end()) {
                pledge->handle(event);
                check(pledge->state() == next->second, state + " accepts an allowed event");
            } else {
                check(throws<InvalidTransitionError>([&] { pledge->handle(event); }) && pledge->state() == state,
                      state + " rejects a forbidden event");
            }
            ++checked;
        }
    }
    check(checked == 30, "all 30 state-event pairs are checked");
}

void interestAndPenalty(const LombardCore& core) {
    auto contract = core.openContract(1, core.createPledge("jewelry", 1, client, jewelryParams()), 100, day0);
    check(near(core.accruedInterest(*contract, day0 + 7), 0), "no interest within the grace period");
    check(near(core.accruedInterest(*contract, day0 + 8), 0.80), "interest for all days after the grace period");
    check(near(core.penalty(*contract, day0 + 30), 0), "no penalty on the due date");
    check(near(core.redemptionAmount(*contract, day0 + 31), 103.60), "redemption on the first overdue day");
    check(near(core.penalty(*contract, day0 + 1000), 100), "penalty is capped by the principal");

    // 1.25 UAH * 0.1 % * 12 days = 1.5 kopecks, so the half kopeck is rounded up.
    auto small = core.openContract(2, core.createPledge("jewelry", 2, client, jewelryParams()), 1.25, day0);
    check(near(core.accruedInterest(*small, day0 + 12), 0.02), "half a kopeck is rounded up");

    PledgeParams car;
    car.set_marketPrice(10000000);
    car.set_manufactureYear(2026);
    car.set_valuationYear(2026);
    auto large = core.openContract(3, core.createPledge("vehicle", 3, client, car), 300000, day0);
    check(near(core.accruedInterest(*large, day0 + 3650), 1095000), "large amounts stay exact in int64 cents");
}

void extensionAndLifecycle(const LombardCore& core) {
    auto contract = core.openContract(1, core.createPledge("jewelry", 1, client, jewelryParams()), 100, day0);
    check(near(core.extendContract(*contract, day0 + 30), 3.00), "extension is allowed on the due date");
    check(contract->pledge()->state() == "Extended" && contract->dueDate() == day0 + 60,
          "extension starts a new period with the same term");
    check(near(core.penalty(*contract, day0 + 61), 0.50), "penalty counts from the new due date");
    check(throws<InvalidTransitionError>([&] { core.extendContract(*contract, day0 + 61); }),
          "extension after the due date is rejected");
    check(contract->payments().size() == 1, "rejected extension does not add a payment");
    check(throws<std::invalid_argument>([&] { core.redeem(*contract, day0 + 29); }),
          "operation before the previous one is rejected");

    check(core.checkOverdue(*contract, day0 + 61) && contract->pledge()->state() == "Expired",
          "contract past its due date becomes expired");
    check(throws<InvalidTransitionError>([&] { core.sell(*contract, day0 + 62); }),
          "expired pledge cannot be sold before listing");
    core.putOnSale(*contract, day0 + 62);
    check(throws<InvalidTransitionError>([&] { core.redemptionAmount(*contract, day0 + 62); }),
          "pledge on sale cannot be redeemed");
    core.sell(*contract, day0 + 63);
    check(contract->pledge()->state() == "Sold", "sale closes the lifecycle");
    check(throws<InvalidTransitionError>([&] { core.redeem(*contract, day0 + 64); }), "sold is terminal");

    auto redeemed = core.openContract(2, core.createPledge("jewelry", 2, client, jewelryParams()), 100, day0);
    check(near(core.redeem(*redeemed, day0), 100), "same-day redemption returns only the principal");
    check(throws<InvalidTransitionError>([&] { core.extendContract(*redeemed, day0 + 1); }),
          "redeemed is terminal");
    check(!core.checkOverdue(*redeemed, day0 + 40), "closed contract is not marked overdue");
}
}  // namespace

int main() {
    const LombardCore core;
    appraisalAndLimits(core);
    invalidInput(core);
    stateEventMatrix(core);
    interestAndPenalty(core);
    extensionAndLifecycle(core);
    if (failures == 0) std::cout << "All C++ core checks passed\n";
    return failures == 0 ? 0 : 1;
}
