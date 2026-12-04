"""
Simulation 1: Bistatic Radar Range & RF Harvesting Link Budget
================================================================
Batteryless IoT Sensor Node - Phase 1 Feasibility Simulation

Proves feasibility of a 10 m operational range under the WPC 2021
EIRP limit (2 W = +33 dBm) by modeling:
  1. Downlink harvesting power (one-way Friis equation)
  2. Uplink backscatter power (two-way bistatic radar equation)

Deliverables:
  - Plot A: Harvested power vs distance, with -19 dBm cold-start line
  - Plot B: Received backscatter power vs distance, with -123 dBm
            CC1200 sensitivity line
  - Summary margin table at d = 1, 3, 5, 10 m
"""

import numpy as np
import matplotlib.pyplot as plt

# ----------------------------------------------------------------
# 1. Constants & Parameters
# ----------------------------------------------------------------
f = 866.3e6                 # Hz, WPC Table IV channel center
c = 3e8                     # m/s
wavelength = c / f          # m  (~0.346 m)

# Antenna gains (linear, converted from dBi)
Gtx_dBi = 12.0
Grx_dBi = 12.0
Gtag_dBi = 2.15
Gtx = 10 ** (Gtx_dBi / 10)
Grx = 10 ** (Grx_dBi / 10)
Gtag = 10 ** (Gtag_dBi / 10)

# WPC 2021 statutory EIRP limit for the Tx Base Station (Table IV, RFID)
EIRP_limit_dBm = 33.0                       # 2 W e.r.p.
EIRP_limit_W = 10 ** (EIRP_limit_dBm / 10) / 1000.0   # linear watts

# Conducted Tx power such that EIRP = Ptx * Gtx stays at the legal limit
Ptx_W = EIRP_limit_W / Gtx                  # digitally attenuated conducted power
Ptx_dBm = 10 * np.log10(Ptx_W * 1000)

# Polarization mismatch: tag dipole tilted at 45 deg vs Tx/Rx verticals/horizontals
theta_pol = np.deg2rad(45)
eta_pol = np.cos(theta_pol) ** 2            # 0.5 -> -3 dB, applied on EACH one-way hop

# Modulator reflection contrast (ADG902 ideal shunt switching)
delta_gamma_sq = 1.0                        # |Delta_Gamma|^2 ~= 1.0

# Sensitivity / cold-start thresholds
Pharv_threshold_dBm = -19.0                 # AEM30940 cold-start floor
Prx_threshold_dBm = -123.0                  # CC1200 receiver sensitivity

# ----------------------------------------------------------------
# 2. Link Equations
# ----------------------------------------------------------------
def harvested_power_dBm(d):
    """One-way Friis downlink harvesting power at distance d (m)."""
    # EIRP (linear, W) = Ptx * Gtx
    eirp_W = Ptx_W * Gtx
    Pharv_W = eirp_W * Gtag * (wavelength / (4 * np.pi * d)) ** 2 * eta_pol
    return 10 * np.log10(Pharv_W * 1000)


def received_backscatter_dBm(d):
    """
    Two-way bistatic backscatter power at distance d (m), derived as two
    chained Friis hops with a reflection at the tag:
      Hop 1 (Tx->tag):  P_inc  = Ptx*Gtx*Gtag * (lambda/(4*pi*d))^2 * eta_pol
      Reflection:       P_refl = P_inc * |Delta_Gamma|^2
      Hop 2 (tag->Rx):  Prx    = P_refl*Grx * (lambda/(4*pi*d))^2 * eta_pol
    Combining: Prx = Ptx*Gtx*Grx*Gtag^2*|DGamma|^2*eta_pol^2*(lambda/(4*pi*d))^4
    NOTE: the source document's closed-form sigma_rcs expression was garbled
    by PDF text extraction (units did not resolve consistently); this
    two-hop derivation is the physically self-consistent equivalent and
    folds in the same -3 dB/hop polarization loss and unity modulator
    contrast the document specifies.
    """
    Prx_W = (Ptx_W * Gtx * Grx * (Gtag ** 2) * delta_gamma_sq
              * (eta_pol ** 2) * (wavelength / (4 * np.pi * d)) ** 4)
    return 10 * np.log10(Prx_W * 1000)


# ----------------------------------------------------------------
# 3. Parametric Sweep
# ----------------------------------------------------------------
d = np.arange(0.5, 15.0 + 0.1, 0.1)         # 0.5 m to 15 m, 0.1 m steps
Pharv = harvested_power_dBm(d)
Prx = received_backscatter_dBm(d)

print(f"Wavelength lambda        : {wavelength*1000:.2f} mm")
print(f"Conducted Tx power (Ptx) : {Ptx_dBm:.2f} dBm  ({Ptx_W*1000:.2f} mW)")
print(f"EIRP (Ptx*Gtx)           : {EIRP_limit_dBm:.2f} dBm (2 W, WPC Table IV limit)")
print(f"Polarization loss/hop    : {10*np.log10(eta_pol):.2f} dB (x2 hops = "
      f"{10*np.log10(eta_pol**2):.2f} dB total on uplink)\n")

# ----------------------------------------------------------------
# 4. Plots
# ----------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 9))

ax1.plot(d, Pharv, color="#1f77b4", linewidth=2, label="Harvested power $P_{harv}(d)$")
ax1.axhline(Pharv_threshold_dBm, color="red", linestyle="--",
            label=f"AEM30940 cold-start floor ({Pharv_threshold_dBm} dBm)")
ax1.axvline(10, color="gray", linestyle=":", alpha=0.7, label="Target range (10 m)")
ax1.set_xlabel("Distance d (m)")
ax1.set_ylabel("Harvested Power (dBm)")
ax1.set_title("Plot A: Downlink Harvesting Power vs Distance")
ax1.grid(True, alpha=0.3)
ax1.legend(loc="upper right", fontsize=9)

ax2.plot(d, Prx, color="#2ca02c", linewidth=2, label="Received backscatter $P_{rx}(d)$")
ax2.axhline(Prx_threshold_dBm, color="red", linestyle="--",
            label=f"CC1200 sensitivity ({Prx_threshold_dBm} dBm)")
ax2.axvline(10, color="gray", linestyle=":", alpha=0.7, label="Target range (10 m)")
ax2.set_xlabel("Distance d (m)")
ax2.set_ylabel("Received Backscatter Power (dBm)")
ax2.set_title("Plot B: Uplink Backscatter Power vs Distance")
ax2.grid(True, alpha=0.3)
ax2.legend(loc="upper right", fontsize=9)

plt.tight_layout()
plt.savefig("/home/claude/sims/sim1_link_budget.png", dpi=200)
plt.close()

# ----------------------------------------------------------------
# 5. Summary Margin Table
# ----------------------------------------------------------------
checkpoints = [1, 3, 5, 10]
print(f"{'d (m)':>6} | {'Pharv (dBm)':>12} | {'Harv Margin (dB)':>17} | "
      f"{'Prx (dBm)':>10} | {'BS Margin (dB)':>15}")
print("-" * 72)
for dc in checkpoints:
    ph = harvested_power_dBm(dc)
    pr = received_backscatter_dBm(dc)
    harv_margin = ph - Pharv_threshold_dBm
    bs_margin = pr - Prx_threshold_dBm
    print(f"{dc:>6} | {ph:>12.2f} | {harv_margin:>17.2f} | "
          f"{pr:>10.2f} | {bs_margin:>15.2f}")
