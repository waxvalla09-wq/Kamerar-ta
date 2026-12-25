"""Kendi karar yöntemin

Harcanan enerjiye göre en çok değeri veren hedefi seçen basit bir yöntem. `score` işlevini değiştirip sonucu karşılaştır:
aynı bütçeyle `rover.mission()` çağrılırsa MERAK-5 çalışır.
"""

import math

import rover

BUDGET = 5.0  # Wh


def score(target, x, y):
    """Büyük olan seçilir."""
    distance = math.dist((x, y), (target.x, target.y))
    return target.expected / (distance + 3)


total = 0.0
while True:
    x, y, _ = rover.pose()
    left = BUDGET - rover.battery().used_wh
    way_home = 0.035 * math.dist((x, y), rover.home)  # düz zeminde metre başına yaklaşık enerji
    options = [t for t in rover.targets() if t.status == "open"]
    if not options or left < way_home + 1.2:
        break
    best = max(options, key=lambda t: score(t, x, y))
    try:
        value = rover.sample(best.id).value
    except rover.RoverError as error:
        print(error)
        break
    total += value
    rover.plot("Toplanan değer", total)
    print(f"{best.id}: {value:.2f}, toplam {total:.2f}, kalan enerji {BUDGET - rover.battery().used_wh:.1f} Wh")

rover.goto(*rover.home)
print(f"Sonuç: {total:.2f} değer, {rover.battery().used_wh:.2f} Wh")
