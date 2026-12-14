import numpy as np
import pymsis

dates = np.array(["2026-11-03T20:00"], dtype="datetime64[m]")

lon, lat, alt = 0, 45, 420   # alt en km

resultat = pymsis.calculate(dates, lon, lat, alt)

#print("Forme du résultat :", resultat.shape)

rho = resultat[0, pymsis.Variable.MASS_DENSITY]
print(f"Densité à {alt} km : {rho:.3e} kg/m³")

print("\nProfil de densité :")
for alt in [300, 400, 500, 600, 800]:
    r = pymsis.calculate(dates, lon, lat, alt)
    print(f"  {alt} km : {r[0, pymsis.Variable.MASS_DENSITY]:.3e} kg/m³")