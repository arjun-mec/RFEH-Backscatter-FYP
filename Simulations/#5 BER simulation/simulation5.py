# -*- coding: utf-8 -*-
"""
Created on Fri Sep 11 08:46:51 2026

@author: Administrator
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy.signal import butter, sosfiltfilt

# =====================================================
# PARAMETERS
# =====================================================
fc = 85e3
Rb = 1.2e3
spb = 200
fs = Rb * spb

N_FRAMES = 2000
SNR_DB = np.arange(-5, 16)

DISPLAY_SNR = 15
DISPLAY_BITS = 16


# =====================================================
# 64-BIT FRAME
# =====================================================
def make_frame():

    preamble = np.array(
        list(map(int, format(0xAAAA, '016b')))
    )

    sync = np.array(
        list(map(int, format(0xD391, '016b')))
    )

    payload = np.random.randint(0, 2, 32)

    return np.r_[preamble, sync, payload]


# =====================================================
# OOK MODULATION
# =====================================================
def modulate(bits):

    data = np.repeat(bits, spb)

    t = np.arange(len(data)) / fs

    carrier = np.cos(2*np.pi*fc*t)

    return data * carrier


# =====================================================
# AWGN + LOW FREQUENCY LEAKAGE
# =====================================================
def channel(tx, snr_db):

    t = np.arange(len(tx)) / fs

    # Low-frequency carrier leakage
    leakage = 2*np.cos(2*np.pi*3e3*t)

    # Energy of one active bit
    Eb = spb / (2*fs)

    N0 = Eb / (10**(snr_db/10))

    noise_std = np.sqrt(N0*fs/2)

    noise = noise_std*np.random.randn(len(tx))

    return tx + leakage + noise


# =====================================================
# 85 kHz BANDPASS FILTER
# =====================================================
def bandpass(x):

    sos = butter(
        4,
        [75e3, 95e3],
        btype='bandpass',
        fs=fs,
        output='sos'
    )

    return sosfiltfilt(sos, x)


# =====================================================
# ENVELOPE DETECTOR
# =====================================================
def envelope(x):

    # Full-wave rectification
    x = np.abs(x)

    # Envelope LPF
    sos = butter(
        4,
        1.5e3,
        btype='lowpass',
        fs=fs,
        output='sos'
    )

    return sosfiltfilt(sos, x)


# =====================================================
# DEMODULATION
# =====================================================
def demodulate(env):

    # Center of every bit
    index = spb//2 + np.arange(64)*spb

    samples = env[index]

    # Known 0xAAAA preamble
    preamble = np.array(
        list(map(int, format(0xAAAA, '016b')))
    )

    # Estimate HIGH and LOW from preamble
    high = np.mean(samples[:16][preamble == 1])
    low  = np.mean(samples[:16][preamble == 0])

    threshold = (high + low)/2

    recovered = (samples > threshold).astype(int)

    return recovered, samples, threshold


# =====================================================
# COMPLETE RECEIVER
# =====================================================
def process(snr):

    bits = make_frame()

    tx = modulate(bits)

    rx = channel(tx, snr)

    # Receiver chain
    filtered = bandpass(rx)

    env = envelope(filtered)

    recovered, samples, threshold = demodulate(env)

    errors = np.sum(bits != recovered)

    return (
        bits,
        tx,
        rx,
        filtered,
        env,
        recovered,
        samples,
        threshold,
        errors
    )


# =====================================================
# BER SIMULATION
# =====================================================
def ber_simulation():

    BER = []

    print("\nSNR(dB)      Errors       BER")
    print("--------------------------------")

    for snr in SNR_DB:

        errors = 0
        total_bits = 0

        for _ in range(N_FRAMES):

            result = process(snr)

            errors += result[-1]

            total_bits += 64

        ber = errors / total_bits

        BER.append(ber)

        print(
            f"{snr:5}      "
            f"{errors:7}      "
            f"{ber:.6e}"
        )

    return np.array(BER)


# =====================================================
# THEORETICAL BER
# =====================================================
def theoretical_ber(snr):

    gamma = 10**(snr/10)

    return 0.5*np.exp(-gamma/2)


# =====================================================
# BER PLOT
# =====================================================
def plot_ber(BER):

    theory = theoretical_ber(SNR_DB)

    plt.figure(figsize=(9,6))

    plt.semilogy(
        SNR_DB,
        np.maximum(BER, 1e-6),
        'o-',
        label='Simulated OOK'
    )

    plt.semilogy(
        SNR_DB,
        theory,
        '--',
        label='Theoretical Non-Coherent OOK'
    )

    plt.xlabel(r'$E_b/N_0$ (dB)')
    plt.ylabel('BER')

    plt.title('BER Performance of 85 kHz OOK')

    plt.grid(True, which='both')

    plt.legend()

    plt.ylim(1e-6, 1)

    plt.show()


# =====================================================
# WAVEFORM PLOT
# =====================================================
def waveform_plot():

    result = process(DISPLAY_SNR)

    bits = result[0]
    rx = result[2]
    filtered = result[3]
    env = result[4]
    recovered = result[5]
    threshold = result[7]

    nbits = DISPLAY_BITS

    N = nbits * spb

    t = np.arange(N)/fs*1000

    # -------------------------------------------------
    # PLOT
    # -------------------------------------------------

    plt.figure(figsize=(12,10))

    # 1. Transmitted bits
    plt.subplot(4,1,1)

    plt.step(
        t,
        np.repeat(bits[:nbits],spb),
        where='post'
    )

    plt.title('Transmitted Bits')
    plt.ylabel('Bit')
    plt.ylim(-0.2,1.2)
    plt.grid()

    # 2. Received RF
    plt.subplot(4,1,2)

    plt.plot(t,rx[:N])

    plt.title('Received Noisy RF Signal')
    plt.ylabel('Amplitude')
    plt.grid()

    # 3. Filtering + envelope
    plt.subplot(4,1,3)

    plt.plot(
        t,
        filtered[:N],
        label='BPF output'
    )

    plt.plot(
        t,
        env[:N],
        label='Envelope'
    )

    plt.axhline(
        threshold,
        linestyle='--',
        label='Adaptive threshold'
    )

    plt.title('Filtering and Envelope Detection')
    plt.ylabel('Amplitude')
    plt.legend()
    plt.grid()

    # 4. Recovered bits
    plt.subplot(4,1,4)

    plt.step(
        t,
        np.repeat(recovered[:nbits],spb),
        where='post'
    )

    plt.title('Recovered Bits')
    plt.ylabel('Bit')
    plt.xlabel('Time (ms)')
    plt.ylim(-0.2,1.2)
    plt.grid()

    plt.tight_layout()

    plt.show()

    # -------------------------------------------------
    # PRINT BITS
    # -------------------------------------------------

    print("\nTransmitted bits:")
    print(''.join(map(str,bits[:nbits])))

    print("\nRecovered bits:")
    print(''.join(map(str,recovered[:nbits])))

    print(
        "\nErrors:",
        np.sum(bits[:nbits] != recovered[:nbits])
    )


# =====================================================
# MAIN
# =====================================================
print("\n======================================")
print("RF ENERGY HARVESTING - SECTION 5")
print("OOK DEMODULATION & BER ANALYSIS")
print("======================================")

print("\nCarrier       :",fc/1e3,"kHz")
print("Data rate     :",Rb/1e3,"kbps")
print("Samples/bit   :",spb)
print("Sampling rate :",fs/1e3,"kHz")
print("Frame         : 64 bits")
print("BPF           : 75-95 kHz")
print("SNR range     : -5 to +15 dB")

BER = ber_simulation()

plot_ber(BER)

waveform_plot()