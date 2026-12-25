"""MERAK-5'e sor

Karar motorunun hedefleri nasıl sıraladığını yazar, en yüksek puanlı iki hedefe gidip numune alır.
"""

import rover

for step in range(2):
    options = rover.candidates(energy_wh=6, minutes=15)
    for c in options:
        if c.rejected:
            print(f"{c.id}: elendi, {c.rejected}")
        else:
            print(f"{c.id}: {c.score} puan, değer {c.value}, yol {c.distance} m, enerji {c.energy_wh} Wh, risk {c.risk}")
    best = options[0]
    if best.rejected:
        break
    sample = rover.sample(best.id)
    rover.log(f"{best.id} alındı, beklenen {best.value}, ölçülen {sample.value}")

rover.goto(*rover.home)
