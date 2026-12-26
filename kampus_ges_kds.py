import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import pydeck as pdk
import numpy as np
import os
import glob
import math
import functools
import io

st.set_page_config(page_title="ETÜ Kampüs GES Karar Destek Simülatörü", layout="wide")


def _streamlit_surumu():
    try:
        return tuple(int(p) for p in st.__version__.split(".")[:2])
    except Exception:
        return (0, 0)


# Streamlit >= 1.50: width="stretch"; daha eski sürümler: use_container_width=True (geriye uyumluluk)
GENIS = {"width": "stretch"} if _streamlit_surumu() >= (1, 50) else {"use_container_width": True}

# ==============================================================================
# SABİTLER VE VERİ (PVsyst V8.1.8 — VC2, 07/12/2026 simülasyon raporu)
# ==============================================================================
VARSAYILAN_BINALAR = [
    "Mühendislik Fakültesi", "Kütüphane", "İktisadi ve İdari Bilimler Fakültesi",
    "Garaj", "YÜTAM", "Sağlık Bilimleri Fakültesi", "Yemekhane", "Yaşam Merkezi",
    "Rektörlük", "Konukevi", "Fen ve Spor Bilimleri Fakültesi"
]

# --- BİNA VERİTABANI (PVsyst VC2 3B sahnesi) ---
tum_binalar = {
    "Mühendislik Fakültesi": {"uygun": "Evet", "kwp": 423.40, "panel": 730, "lat": 39.91966, "lon": 41.24011, "not": "Güney, batı ve doğu eğimli yüzeyler; cam ışıklık ve teraslar boş bırakıldı."},
    "Kütüphane": {"uygun": "Evet", "kwp": 200.68, "panel": 346, "lat": 39.91944, "lon": 41.23863, "not": "Çapraz beşik çatı; güneydoğu ve güneybatı yüzeyleri."},
    "Rektörlük": {"uygun": "Evet", "kwp": 261.00, "panel": 450, "lat": 39.91802, "lon": 41.24109, "not": "Kule arkalarında gölge payı bırakıldı."},
    "Garaj": {"uygun": "Evet", "kwp": 276.08, "panel": 476, "lat": 39.92882, "lon": 41.23732, "not": "Engelsiz eğimli düz çatı."},
    "YÜTAM": {"uygun": "Evet", "kwp": 215.76, "panel": 372, "lat": 39.92254, "lon": 41.24083, "not": "Temiz kırma çatı."},
    "Sağlık Bilimleri Fakültesi": {"uygun": "Evet", "kwp": 161.82, "panel": 279, "lat": 39.91804, "lon": 41.23716, "not": "Baca ve çatı kapağı çevresi boş bırakıldı."},
    "Konukevi": {"uygun": "Evet", "kwp": 29.58, "panel": 51, "lat": 39.91939, "lon": 41.22548, "not": "Mahya bacaları için güvenlik boşluğu."},
    "Yemekhane": {"uygun": "Evet", "kwp": 156.60, "panel": 270, "lat": 39.92210, "lon": 41.23636, "not": "Eğimli kavisli çatı."},
    "Yaşam Merkezi": {"uygun": "Evet", "kwp": 98.02, "panel": 169, "lat": 39.92137, "lon": 41.23516, "not": "Serbest çokgen yerleşim."},
    "İktisadi ve İdari Bilimler Fakültesi": {"uygun": "Evet", "kwp": 298.70, "panel": 515, "lat": 39.91727, "lon": 41.23575, "not": "Beş aktif yüzey."},
    "Fen ve Spor Bilimleri Fakültesi": {"uygun": "Evet", "kwp": 116.58, "panel": 201, "lat": 39.92621, "lon": 41.24123, "not": "Yalnızca idari kanat."},

    "Spor Salonu": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92667, "lon": 41.24044, "not": "Kavisli (tonoz) çelik çatı; statik açıdan elverişsiz."},
    "Tribün": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92537, "lon": 41.23610, "not": "Konsol çelik tribün çatısı; kar yükü taşıma kapasitesi belgelenmediği ve statik tahkik yapılmadığı için elverişsiz görüldü (TS EN 1991-1-3 tahkiki önerilir)."},
    "Cami": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92355, "lon": 41.23582, "not": "Kubbeli mimari; yerleşime uygun değil."},
    "Kız Yurdu": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92073, "lon": 41.22391, "not": "Bağımsız abonelik; kurumsal mahsuplaşma kapsamı dışında."},
    "Lojmanlar": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92208, "lon": 41.21847, "not": "Bireysel mesken aboneliği; kurumsal mahsuplaşma kapsamı dışında."}
}
UYGUN_BINALAR = [b for b, v in tum_binalar.items() if v["uygun"] == "Evet"]

# --- ETÜ RESMİ ELEKTRİK TÜKETİM KAYITLARI (kWh) ---
ETU_TUKETIM = {
    "2023": 3_983_231.00,
    "2024": 3_693_674.00,
    "2025": 3_900_128.72,
}
ETU_ORT_TUKETIM = float(np.mean(list(ETU_TUKETIM.values())))

# --- PVsyst VC2 BAZ PARAMETRELERİ ---
CAP_FULL = 2238.22           # kWp (3.859 x 580 Wp)
PANEL_FULL = 3859            # adet
GEN_FULL = 3_617_987.0       # kWh/yıl
ESOLAR_FULL = 1_260_624.0    # kWh/yıl (öz tüketim)
EGRID_FULL = 2_357_363.0     # kWh/yıl (şebekeye satış)
EUSER_PVSYST = 2_073_000.0   # kWh/yıl (PVsyst VC2 saatlik yük profili)
OZGUL_VERIM = GEN_FULL / CAP_FULL  # kWh/kWp/yıl

# Öz tüketim doygunluk eğrisi: tam kampüs üretiminde PVsyst E_Solar değerini birebir verir.
# E_maks gerekçesi: sentetik yük profilinin güneşli gündüz saatlerindeki fiziksel talep tavanı
#   261 hafta içi × 9 sa × 560 kW + 104 hafta sonu × 9 sa × 40 kW = 1.352.880 kWh (08:00–16:00 çekirdek);
#   bahar/yaz 07:00 ve 17:00 omuz saatleriyle 1.404–1.455 MWh → 1.420 MWh (E_User'ın %68,5'i).
#   Küçük sistemde eğrinin başlangıç eğimi E_maks·κ/GEN_FULL ≈ 0,86 (ilk kWh'lerin %86'sı anında tüketilir).
# κ, E_maks ne olursa olsun tam kampüste E_Solar = 1.260.624 kWh verecek biçimde yeniden kalibre edilir;
# E_maks yalnızca alt kümelerin (Shapley, bütçe) eğriliğini değiştirir → emax parametresiyle duyarlılık (E_MAKS_ARALIK).
E_MAX_DAY = 1_420_000.0
K_SAT = -np.log(1.0 - ESOLAR_FULL / E_MAX_DAY)
# Fiziksel alt sınır: E_maks ≈ 1,373 GWh'nin altında eğrinin başlangıç eğimi 0,95'i aşar (üretimin %95'inden fazlası
# anında tüketilemez); duyarlılık aralığı bu nedenle 1,38–1,60 GWh alınır.
E_MAKS_ARALIK = (1_380_000.0, 1_600_000.0)


def k_sat_hesapla(emax):
    """Verilen E_maks için tam kampüs PVsyst E_Solar değerini birebir veren hız katsayısı κ."""
    if emax <= ESOLAR_FULL:
        raise ValueError("E_maks, tam kampüs öz tüketiminden (1.260.624 kWh) büyük olmalıdır")
    return -np.log(1.0 - ESOLAR_FULL / emax)


# --- AYLIK VERİLER (yük profili ölçekleme duyarlılığı ve BESS aylık çevrim kontrolü) ---
AY_GUN = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
# ETÜ 2025 aylık elektrik faturaları (kWh); toplam 3.900.708 kWh (yıllık resmî kayıt 3.900.128,72 kWh, fark %0,015).
FATURA_2025_AYLIK = (417334, 412887, 343137, 303441, 255153, 259832, 289204, 301407, 260697, 312922, 330293, 414401)
# PVsyst VC2 sentetik yük profili aylık E_User (kWh); toplam 2.073.000.
EUSER_AYLIK = (181560, 158880, 174960, 167400, 181560, 167400, 174960, 181560, 160800, 181560, 174000, 168360)
# PVsyst VC2 aylık E_Solar ve E_Grid (kWh).
ESOLAR_AYLIK_VC2 = (82945, 85642, 108783, 107012, 125018, 122076, 127576, 130766, 107664, 106718, 90132, 66292)
EGRID_AYLIK_VC2 = (69662, 111692, 206846, 228701, 264300, 315245, 320956, 288086, 247368, 159459, 83568, 61479)

# --- ÖZGÜL VERİM BELİRSİZLİĞİ: PVGIS-SARAH3 IŞINIM SERİSİ + PVsyst VC2 P50–P90 SİSTEM BELİRSİZLİKLERİ ---
# İklim: PVGIS-SARAH3, 39,920° K / 41,240° D (ETÜ), 2005–2023 aylık H(i) serisi (8° eğim, 19 yıl × 12 ay = 228 gözlem).
# Yıllık H(i) toplamlarının ortalaması 1.699,38 kWh/m², örneklem std. sapması (ddof = 1) 53,78 kWh/m² → σ_iklim = %3,1648.
PVGIS_IKLIM_SIGMA = 0.031648
# Sistem: PVsyst V8.1.8 VC2 P50–P90 sekmesi — PV modül modelleme/parametre %1,00, invertör verimi %0,50,
# kirlenme/uyumsuzluk %1,00, tahmini degradasyon %1,00 (bağımsız bileşenler, kareler toplamının karekökü).
PVSYST_SISTEM_SIGMA = math.sqrt(0.01 ** 2 + 0.005 ** 2 + 0.01 ** 2 + 0.01 ** 2)   # ≈ 0,018028 (%1,80)
# Birleşik özgül verim belirsizliği (RSS): √(%3,1648² + %1,8028²) = %3,6423 → 0,0364 (Tornado P90/P10 ve Monte Carlo σ).
SIGMA_VERIM_BAZ = round(math.sqrt(PVGIS_IKLIM_SIGMA ** 2 + PVSYST_SISTEM_SIGMA ** 2), 4)
# İki uydu veri tabanı arası fark (stres testi): PVGIS-SARAH3 8° ortalama H(i) / Meteonorm 9.0 GlobInc (PVsyst VC2).
PVGIS_GLOBINC_ORT = 1699.38      # kWh/m²·yıl, PVGIS-SARAH3 2005–2023
METEONORM_GLOBINC = 1908.8       # kWh/m²·yıl, Meteonorm 9.0 (PVsyst VC2 GlobInc)
PVGIS_VERIM_ORANI = PVGIS_GLOBINC_ORT / METEONORM_GLOBINC   # ≈ 0,8903 (−%10,97)

# --- EKONOMİK VARSAYIMLAR (VC2 + 4 GERÇEK VERİ PAKETİYLE AMPİRİK KALİBRASYON, Aralık 2026) ---
PROJE_OMRU = 25
# EUR enflasyonu %2,0 (KORU): ECB SPF 2026 Ç4 uzun vadeli (5 yıl sonrası) HICP beklentisi ≈ %2,0; ECB fiyat istikrarı hedefi.
# Tarife yıllık artışı da bu değerle (nominal EUR, reel ≈ %0) modellenir; EPDK 2016→2026 EUR CAGR alış +%0,24, satış −%1,25
# olduğundan %0 'ampirik' senaryo olarak ayrıca raporlanır (Paket 1).
ENFLASYON = 0.02
BOZUNUM = 0.004
# Sermaye maliyeti %7,50 (KORU, Tornado %6,0 / %9,0): HMB 2026 EUR cinsi Hazine eurobond getirileri + ülke/proje risk primi
# aralığıyla uyumlu (Paket 3); PVsyst VC2 iskonto oranıyla aynıdır.
ISKONTO_BAZ = 0.075
# Tarife bazları (KORU): EPDK 2026 tarife tabloları; 0,1200 €/kWh ve 0,0472 €/kWh, TCMB EVDS Aralık 2026 ortalama
# kuru 55,1252 TL/€ ile ±%0,2 içinde tutarlıdır (Paket 1).
TARIFE_SATIS_Y1 = 0.04720        # €/kWh, LÜ-2 veriş yönlü dağıtım bedeli düşülmüş net satış bedeli
TARIFE_OZTUK_Y1 = 0.12000        # €/kWh, kamu OG perakende birim maliyeti
EUR_TL_GOSTERIM = 55.13          # TL/€, yalnız gösterim: TCMB EVDS Aralık 2026 ortalaması 55,1252 (eski 55,8)
ALIM_SURESI = 10                 # yıl, ihtiyaç fazlası enerjinin tarifeden satın alınma süresi
# Alım süresi sonunda satış bedeli düşüşü %45 (eski %37): EPİAŞ PTF 2024–2026 güneş yakalama fiyatı rejimi
# (yakalama oranı 2026'da 0,655; Paket 2). Monte Carlo Üçgen [0,25; 0,45; 0,70], Tornado %70 / %25.
SURE_SONU_DUSUS = 0.45
# PVsyst VC2 raporunun kendi girdisi: 11. yıldan itibaren uygulanan satış bedeli, %37 düşüşe karşılık gelir.
# Mutabakat modu (inv_yenileme_modu = "pvsyst") VC2'yi birebir yeniden üretmek için bu değeri kullanır.
PVSYST_VC2_SURE_SONU_DUSUS = 0.37
# YEK-G belge birim fiyatı 0,05 €/MWh (eski 0,50): EPİAŞ YEK-G 2021–2026 işlemleri; güneş kaynaklı belge işlemi yok (Paket 2).
YEKG_FIYATI = 0.05
PPA_VARSAYILAN = 0.100           # €/kWh, ESCO/PPA ikili anlaşma birim fiyatı (ETÜ'nün ödediği, KDV dâhil)
# KDV (KDVK Md. 1 ve 28 genel oran %20). Kamu/ETÜ iktisadi işletme değildir; yüklenilen KDV'yi indiremez (KDVK Md. 29),
# bu nedenle Kamu ana senaryosunda CAPEX, OPEX, BESS ve yeniden yatırımlar KDV dâhil alınır (0,1200 €/kWh öz tüketim
# değeri de KDV dâhildir → tutarlı taban). Ticari ve ESCO yatırımcısı KDV'yi indirir: maliyetler ve öz tüketim / PPA
# geliri KDV hariç alınır. PVsyst mutabakat modu VC2 girdileri birebir yeniden üretilsin diye KDV'siz çalışır.
KDV_ORANI = 0.20
KVK_ZARAR_SURESI = 5             # KVK Md. 9: zarar en fazla 5 yıl mahsup edilir
VUK_OMUR = 10                    # yıl, amortisman süresi (hurda değeri 0)

# --- İNVERTÖR KATALOĞU (AC kademe) ---
# 125 kW kademesi VC2 birim fiyatlarıdır; küçük kademeler parametrik piyasa tahminidir (teklifle güncellenmelidir).
INVERTOR_KATALOGU = (
    ("Sunny Tripower 125", 125, 5500.0, 1500.0),
    ("Sunny Tripower 50", 50, 3000.0, 800.0),
    ("Sunny Tripower X 30", 30, 2300.0, 600.0),
    ("Sunny Tripower X 15", 15, 1600.0, 400.0),
)
DC_AC_HEDEF = 1.12               # VC2 nominal güç oranı
# İnvertör gömülü karbonu (baz): PVsyst VC2 veri tabanı 323 kgCO2/ünite (125 kWac) → 2,584 kgCO2/kWac.
# Çapraz kontrol: SMA Sunny Highpower PEAK3 (150 kWac) Fraunhofer IBP LCA'sı, malzeme ve bileşen üretimi 903 kgCO2e
# → ≈ 6,02 kgCO2/kWac (yalnızca malzeme/bileşen; montaj enerjisi ve taşıma hariç). Etkisi toplam LCE'nin < %0,2'sidir.
INV_LCE_KG_PER_KW = 323.0 / 125.0
INV_LCE_SMA_KG_PER_KW = 903.0 / 150.0

# --- PVsyst VC2 GÖMÜLÜ KARBON (LCE) KALEMLERİ ---
LCE_MODUL_FULL_T = 3833.068      # tCO2 (1.713 kgCO2/kWp)
LCE_SEHPA_FULL_T = 391.396       # tCO2 (3,26 kgCO2/kg)
SEHPA_KG_FULL = 120_000.0
# Şebeke emisyon faktörleri: ETKB-EVÇED 2024 hesaplama dönemi (yayım 10.12.2026), eski tek faktör 0,489 (IEA) yerine:
# - Kapsam 2 envanteri (GHG Protokolü, konum bazlı): dağıtım hattına bağlı tüketim noktası EF, ETKB-EVÇED-FRM-042 Rev.01.
#   Yalnızca öz tüketilen enerjiye uygulanır; birimi PVsyst LCE ile aynıdır (CO2-eşdeğer).
EMISYON_KAPSAM2 = 0.462          # tCO2-eşd./MWh = kgCO2-eşd./kWh
# - Proje bazlı kaçınılan emisyon (CPBT, net azaltım, Sosyal NBD): güneş ve rüzgâr birleşik marjı
#   CM = 0,75·OM + 0,25·BM = 0,75·0,7499 + 0,25·0,3192, ETKB-EVÇED-FRM-039 Rev.03 (CDM Tool 07). Tüm üretime uygulanır.
EMISYON_BIRLESIK_MARJ = 0.6422   # tCO2/MWh = kgCO2/kWh
OGRENCI_SAYISI = 5876            # ETÜ öğrenci sayısı (öğrenci başına emisyon göstergesi için)
BESS_LCE_T_PER_KWH = 0.085       # tCO2/kWh (85 kgCO2/kWh, LFP batarya; parametrik, kullanılabilir kWh'e uygulanır)

# --- BATARYA (BESS): KULLANILABİLİR kWh TANIMI (Paket 3: NREL ATB/Cole vd. 2025, Fraunhofer ISE 2024) ---
# Kapasite ve birim fiyat kullanılabilir (usable) kWh başınadır; bu nedenle ayrıca DoD uygulanmaz (DoD = 1,00).
BESS_BIRIM_FIYAT = 300.0         # €/kWh kullanılabilir, kurulu sistem (eski 250 €/kWh nominal, DoD 0,85 ile ≈ 294 €/kWh kull.)
BESS_RTE = 0.88                  # gidiş-dönüş verimi (KORU)
BESS_DOD = 1.00                  # kullanılabilir kapasite tanımı (eski 0,85 nominal tanım)
BESS_YILLIK_CEVRIM = 300.0       # tam eşdeğer çevrim/yıl (eski 320)
BESS_OPEX_ORANI = 0.02           # yıllık sabit O&M, CAPEX'in %'si (eski %1,5)
BESS_YENILEME_YILI = 15          # batarya modülü yenileme yılı (eski 12)
BESS_YENILEME_ORANI = 0.50       # yenileme bedeli, ilk BESS CAPEX'inin payı, enflasyonla (eski %60)

# Mevcut invertör sigorta oranı: PVsyst VC2 sigorta oranı %0,43 (ilk sürümdeki açıklama: aday invertörün %1,93'ü =
# %1,50 önleyici bakım + %0,43 VC2 sigortası). "Mevcut invertör yıllık bakım" kaydırıcısı sigortayı içermediğinden
# elde tutma seçeneğine aynı sigorta oranı ayrıca eklenir (iki seçenek aynı sigorta tabanıyla karşılaştırılır).
INV_SIGORTA_ORANI = 0.0043

# --- PVsyst VC2 RAPORUNDA YAYIMLANAN DEĞERLER (mutabakat referansı) ---
PVSYST_VC2_OZET = {
    "CAPEX (€)": 1_282_006.85,
    "1. Yıl OPEX (€)": 32_278.00,
    "Ortalama OPEX, enflasyonsuz (€/yıl)": 32_864.67,
    "Ortalama OPEX, enflasyonlu (€/yıl)": 42_191.49,
    "NBD (€)": 1_370_781.05,
    "İKO (%)": 18.36,
    "Geri Ödeme Süresi (yıl)": 7.1,
    "Yatırımın Geri Dönüşü (%)": 106.9,
    "Yıllık Üretim (kWh)": 3_617_987.0,
    "Öz Tüketim E_Solar (kWh)": 1_260_624.0,
    "Şebekeye Satış E_Grid (kWh)": 2_357_363.0,
    "LCOE (€/kWh)": 0.0579,
}
# Yıl: (Elektrik satışı, İşletme gideri, Öz tüketim tasarrufu, Birikmiş kâr)
PVSYST_VC2_YILLIK = {
    1: (111268, 32278, 151275, -1067807), 2: (113039, 32924, 153683, -865494),
    3: (114838, 33582, 156130, -674407), 4: (116667, 34254, 158615, -493925),
    5: (118524, 34939, 161141, -323459), 6: (120411, 35638, 163706, -162454),
    7: (122328, 36350, 166312, -10385), 8: (124275, 37077, 168960, 133243),
    9: (126254, 37819, 171650, 268899), 10: (128264, 38575, 174382, 397025),
    11: (80483, 39347, 177159, 495551), 12: (80161, 49252, 179979, 584093),
    13: (79840, 40936, 182844, 670699), 14: (79521, 41755, 185755, 751907),
    15: (79203, 42590, 188712, 828060), 16: (78886, 43442, 191717, 899476),
    17: (78571, 44311, 194769, 966456), 18: (78256, 45197, 197869, 1029280),
    19: (77943, 46101, 201019, 1088210), 20: (77631, 47023, 204220, 1143492),
    21: (77321, 47963, 207471, 1195355), 22: (77012, 48923, 210774, 1244014),
    23: (76704, 49901, 214129, 1289670), 24: (76397, 50899, 217538, 1332512),
    25: (76091, 63712, 221001, 1370781),
}

IS_MODELI_ADLARI = {
    "kamu": "Kamu / ETÜ (vergi dışı)",
    "ticari": "Ticari öz tüketim / iktisadi işletme",
    "esco": "ESCO / PPA (ikili anlaşma ile satış)",
}


# ==============================================================================
# FİNANSAL VE MÜHENDİSLİK EKONOMİSİ FONKSİYONLARI
# ==============================================================================
def resim_bul(dosya_adi_koku):
    bulunan = glob.glob(f"{dosya_adi_koku}.*")
    return bulunan[0] if bulunan else None


def iko_hesapla(nakit_akislari):
    """NBD = 0 denklemini sağlayan İç Kârlılık Oranını (İKO) ikiye bölme yöntemiyle hesaplar.
    Geleneksel (tek işaret değişimli) akışlar için tekil kök verir; iskontosuz toplam <= 0 ise None döner."""
    if sum(nakit_akislari) <= 0:
        return None
    low, high = -0.95, 5.0
    for _ in range(100):
        mid = (low + high) / 2.0
        npv = sum(cf / ((1.0 + mid) ** t) for t, cf in enumerate(nakit_akislari))
        if npv > 0:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def isaret_degisimi(nakit_akislari):
    isaretler = [np.sign(c) for c in nakit_akislari if abs(c) > 1e-9]
    return sum(1 for a, b in zip(isaretler, isaretler[1:]) if a != b)


def faktor_p_a(i, n):
    if i == 0:
        return float(n)
    return ((1.0 + i) ** n - 1.0) / (i * ((1.0 + i) ** n))


def faktor_a_p(i, n):
    return 1.0 / faktor_p_a(i, n)


def faktor_f_p(i, n):
    return (1.0 + i) ** n


def amortisman_programi(tutar, n_yil=VUK_OMUR, yontem="Doğrusal (DA)"):
    """n yıllık amortisman paylarını ve yıl sonu defter değerlerini hesaplar (hurda değeri = 0)."""
    paylar, defter = [], []
    kalan = tutar
    if yontem == "Doğrusal (DA)":
        yillik = tutar / n_yil
        for _ in range(n_yil):
            paylar.append(yillik)
            kalan = max(0.0, kalan - yillik)
            defter.append(kalan)
    elif yontem == "YTAA":
        toplam_yil = n_yil * (n_yil + 1) / 2.0
        for t in range(1, n_yil + 1):
            ap = ((n_yil - t + 1) / toplam_yil) * tutar
            paylar.append(ap)
            kalan = max(0.0, kalan - ap)
            defter.append(kalan)
    else:  # Karma: azalan bakiyeler (normal oranın 2 katı, en fazla %50) -> doğrusala geçiş
        oran_ab = min(0.50, 2.0 / n_yil)
        donusum_yapildi = False
        da_sabit = 0.0
        for t in range(1, n_yil + 1):
            kalan_omur = n_yil - t + 1
            if not donusum_yapildi:
                ap_ab = kalan * oran_ab
                ap_da = kalan / kalan_omur
                if ap_da >= ap_ab:
                    donusum_yapildi = True
                    da_sabit = ap_da
                    ap = da_sabit
                else:
                    ap = ap_ab
            else:
                ap = da_sabit
            paylar.append(ap)
            kalan = max(0.0, kalan - ap)
            defter.append(kalan)
    return paylar, defter


def kvk_vergi_hesapla(ham_matrahlar, vergi_orani, zarar_suresi=KVK_ZARAR_SURESI):
    """Yıllık ham matrahlardan, KVK Md. 9 uyarınca geçmiş yıl zararlarını en eski yıldan başlayarak
    ve en fazla `zarar_suresi` yıl içinde mahsup ederek kurumlar vergisini hesaplar.
    Dönüş: [(vergiye tabi gelir, mahsup edilen zarar, süresi dolan zarar, vergi), ...]"""
    zararlar = []  # [doğduğu yıl, kalan tutar]
    sonuc = []
    for yil, ham in enumerate(ham_matrahlar, start=1):
        suresi_dolan = sum(z[1] for z in zararlar if yil - z[0] > zarar_suresi)
        zararlar = [z for z in zararlar if yil - z[0] <= zarar_suresi]
        mahsup = 0.0
        if ham > 0:
            kalan = ham
            for z in zararlar:
                d = min(z[1], kalan)
                z[1] -= d
                kalan -= d
                mahsup += d
                if kalan <= 1e-9:
                    break
            zararlar = [z for z in zararlar if z[1] > 1e-9]
            matrah = kalan
        else:
            matrah = 0.0
            if ham < 0:
                zararlar.append([yil, -ham])
        sonuc.append((matrah, mahsup, suresi_dolan, matrah * vergi_orani))
    return sonuc


@functools.lru_cache(maxsize=None)
def _invertor_dp(gerekli_birim):
    """5 kW'lık birimlerle örtme problemi: toplam AC gücü >= gerekli olan en düşük maliyetli invertör seti."""
    kalemler = [(int(kw // 5), ekip + kur) for _, kw, ekip, kur in INVERTOR_KATALOGU]
    m = len(kalemler)
    inf = float("inf")
    maliyet = [0.0] + [inf] * gerekli_birim
    adet = [0] + [0] * gerekli_birim
    secim = [(0,) * m] + [None] * gerekli_birim
    for u in range(1, gerekli_birim + 1):
        for j, (b, c) in enumerate(kalemler):
            onceki = max(0, u - b)
            aday_m = maliyet[onceki] + c
            aday_n = adet[onceki] + 1
            if aday_m < maliyet[u] - 1e-9 or (abs(aday_m - maliyet[u]) <= 1e-9 and aday_n < adet[u]):
                maliyet[u] = aday_m
                adet[u] = aday_n
                s = list(secim[onceki])
                s[j] += 1
                secim[u] = tuple(s)
    return secim[gerekli_birim]


def invertor_sec(kwp):
    """Seçili DC güç için DC/AC <= 1,12 sağlayan en düşük maliyetli invertör kombinasyonu."""
    gerekli_kw = kwp / DC_AC_HEDEF
    birim = max(1, int(math.ceil(gerekli_kw / 5.0 - 1e-9)))
    sayilar = _invertor_dp(birim)
    ekipman = kurulum = toplam_kw = 0.0
    parcalar = []
    for (ad, kw, ekip, kur), n in zip(INVERTOR_KATALOGU, sayilar):
        if n:
            ekipman += n * ekip
            kurulum += n * kur
            toplam_kw += n * kw
            parcalar.append(f"{n} × {ad}")
    return {
        "adet": int(sum(sayilar)), "ekipman": ekipman, "kurulum": kurulum,
        "toplam_kw": toplam_kw, "dagilim": " + ".join(parcalar), "dc_ac": kwp / toplam_kw
    }


def aylik_olcekli_oz_tuketim(x_enerji, emax=E_MAX_DAY, k_sat=None):
    """Yük profili ölçekleme duyarlılığı (yuk_profili = "fatura2025"). VC2 aylık E_Solar'ı yıllık doygunluk eğrisiyle
    aynı κ altında aylara dağıtır (E_maks,m = E_Solar,m / (1 − e^(−κ)), Σ E_maks,m = E_maks) ve her ayın yükünü
    s_m = Fatura_2025,m / E_User,m ile ölçekler. x_enerji: üretimin tam kampüs VC2 üretimine oranı.
    Döndürür: (yıllık öz tüketim kWh, ölçekli yıllık yük kWh)."""
    k = k_sat_hesapla(emax) if k_sat is None else k_sat
    payda = 1.0 - np.exp(-k)
    es_top = float(sum(ESOLAR_AYLIK_VC2))
    gen_top = float(sum(ESOLAR_AYLIK_VC2) + sum(EGRID_AYLIK_VC2))
    toplam = 0.0
    for es_m, eg_m, fat_m, eu_m in zip(ESOLAR_AYLIK_VC2, EGRID_AYLIK_VC2, FATURA_2025_AYLIK, EUSER_AYLIK):
        emax_m = es_m * (ESOLAR_FULL / es_top) / payda
        gen_m = (es_m + eg_m) * (GEN_FULL / gen_top)
        s_m = fat_m / eu_m
        toplam += min(0.95 * gen_m * x_enerji, s_m * emax_m * (1.0 - np.exp(-k * x_enerji / s_m)))
    return toplam, float(sum(FATURA_2025_AYLIK))


def bess_aylik_cevrim_kontrolu(bess_kwh, kwp=CAP_FULL, yuk_profili="sentetik", rte=BESS_RTE):
    """BESS 300 çevrim/yıl kabulünün aylık enerji dengesiyle sınanması (üst sınır). Her ay için ortalama günlük
    gündüz fazlası (E_Grid,m / gün) ve gece talebi ((E_User,m − E_Solar,m) / gün) bataryayı en fazla
    min(1; fazla/C; gece/(η·C)) tam çevrime sınırlar. Gün içi ve günler arası değişkenlik (bulutlu/karlı günler)
    modellenmediğinden sonuç da bir üst sınırdır; gerçek çevrim sayısı saatlik OSOS verisiyle doğrulanmalıdır."""
    if bess_kwh <= 0:
        return None
    oran = kwp / CAP_FULL
    satirlar = []
    for m in range(12):
        gen_m = (ESOLAR_AYLIK_VC2[m] + EGRID_AYLIK_VC2[m]) * oran
        s_m = FATURA_2025_AYLIK[m] / EUSER_AYLIK[m] if yuk_profili == "fatura2025" else 1.0
        if yuk_profili == "fatura2025":
            emax_m = ESOLAR_AYLIK_VC2[m] / (ESOLAR_FULL / E_MAX_DAY)
            es_m = min(0.95 * gen_m, s_m * emax_m * (1.0 - np.exp(-K_SAT * oran / s_m)))
        else:
            es_m = ESOLAR_AYLIK_VC2[m] if abs(oran - 1.0) < 1e-9 else ESOLAR_AYLIK_VC2[m] / ESOLAR_FULL * \
                min(GEN_FULL * oran * 0.95, E_MAX_DAY * (1.0 - np.exp(-K_SAT * oran)))
        fazla_gun = max(0.0, gen_m - es_m) / AY_GUN[m]
        gece_gun = max(0.0, s_m * EUSER_AYLIK[m] - es_m) / AY_GUN[m]
        cevrim_gun = min(1.0, fazla_gun / bess_kwh, gece_gun / (rte * bess_kwh))
        satirlar.append({"Ay": m + 1, "Gün": AY_GUN[m], "Günlük fazla (kWh)": fazla_gun,
                         "Günlük gece talebi (kWh)": gece_gun, "Çevrim/gün (üst sınır)": cevrim_gun,
                         "Aylık çevrim (üst sınır)": cevrim_gun * AY_GUN[m]})
    df = pd.DataFrame(satirlar)
    return {"tablo": df, "yillik_ust_sinir": float(df["Aylık çevrim (üst sınır)"].sum())}


def simulasyon_hesapla(
    kwp,
    panels,
    bess_kwh=0.0,
    bess_birim_fiyat=BESS_BIRIM_FIYAT,
    inv_yenileme_modu="gercek",
    iskonto=ISKONTO_BAZ,
    vergi_orani=0.0,
    amortisman_yontemi="Doğrusal (DA)",
    is_modeli="kamu",
    ppa_fiyati=PPA_VARSAYILAN,
    satis_tarifesi=TARIFE_SATIS_Y1,
    oztuk_tarifesi=TARIFE_OZTUK_Y1,
    capex_carpan=1.0,
    verim_carpan=1.0,
    oztuk_artis=ENFLASYON,
    satis_artis=ENFLASYON,
    sure_sonu_dusus=None,
    opex_carpan=1.0, kdv_orani=None, detay=True, iko=True,
    yuk_profili="sentetik", emax=None, bess_cevrim=None,
):
    """
    Seçili kapasite, iş modeli ve parametrelere göre 25 yıllık nakit akışı ile NBD, İKO, EDYK, LCOE
    ve geri ödeme metriklerini hesaplar.

    inv_yenileme_modu:
      "gercek" -> 12. yılda invertör ekipman + kurulum bedeli yeniden yatırım olarak harcanır,
                  vergili modellerde aktifleştirilip 10 yıl amorti edilir (25. yılda yenileme yok).
      "pvsyst" -> PVsyst VC2 girdisinin aynısı: 12. ve 25. yılda (ekipman / 12) tutarında işletme gideri.
    sure_sonu_dusus:
      None     -> mutabakat modunda VC2'nin kendi girdisi PVSYST_VC2_SURE_SONU_DUSUS (%37), diğer modlarda
                  ampirik baz SURE_SONU_DUSUS (%45). Açık bir değer verilirse (Tornado, Monte Carlo) her modda o kullanılır.
    BESS: kapasite ve birim fiyat kullanılabilir kWh başınadır (DoD = 1,00); RTE %88, 300 çevrim/yıl, O&M CAPEX'in
      %2'si, 15. yılda ilk BESS CAPEX'inin %50'si (enflasyonlu) yenileme. Vergili modellerde her yeniden yatırım
      gerçekleştiği yıldan itibaren 10 yıl amorti edilir.
    is_modeli:
      "kamu"   -> vergi yok; gelir = satış + öz tüketim tasarrufu.
      "ticari" -> öz tüketim tasarrufu gider azaltımı olarak matraha girer.
      "esco"   -> yatırımcı öz tüketilen enerjiyi ikili anlaşma (PPA) fiyatıyla üniversiteye satar;
                  üniversitenin kalan fatura tasarrufu ayrı izlenir.
    İskonto: proje %100 öz kaynakla (borçsuz) finanse edildiğinden borç faizi vergi kalkanı yoktur; vergi öncesi ve
      vergi sonrası nakit akışları aynı öz kaynak sermaye maliyetiyle (r = i) indirgenir. (Eski sürümdeki
      i × (1 − t) dönüşümü borç finansmanına özgü olduğundan kaldırılmıştır.)
    kdv_orani:
      None     -> Kamu modelinde (gerçekçi mod) KDV_ORANI (%20): CAPEX, OPEX, BESS ve yeniden yatırımlar KDV dâhil;
                  Ticari/ESCO ve PVsyst mutabakat modunda 0. Ticari modelde öz tüketim tasarrufu, ESCO'da yatırımcının
                  PPA geliri KDV hariç (÷ 1,20) alınır; ESCO'da ETÜ'nün tasarrufu KDV dâhil tarife ve PPA ile hesaplanır.
    yuk_profili:
      "sentetik"   -> PVsyst VC2 yıllık doygunluk eğrisi (2.073 MWh sentetik yük; baz, mutabakatlı).
      "fatura2025" -> duyarlılık: VC2 aylık E_Solar profili, ETÜ 2025 aylık faturaları / sentetik aylık E_User oranıyla
                      (s_m) ölçeklenmiş yük altında E_öz,m(x) = min(0,95·G_m·x, s_m·E_maks,m·(1 − e^(−κ·x/s_m))).
                      (Saatlik öz tüketimin min(G, s·L) = s·min(G/s, L) homojenliğinden; yük biçiminin aynı kaldığı varsayılır.)
    emax: doygunluk eğrisi üst asimptotu (kWh/yıl); None -> E_MAX_DAY. κ her değerde tam kampüs VC2 E_Solar'ı verecek
      biçimde yeniden kalibre edilir.
    bess_cevrim: yıllık tam eşdeğer çevrim; None -> BESS_YILLIK_CEVRIM (300, üst sınır kabulü).
    """
    if kwp <= 0:
        return None
    if is_modeli == "kamu":
        vergi_orani = 0.0
    if sure_sonu_dusus is None:
        sure_sonu_dusus = PVSYST_VC2_SURE_SONU_DUSUS if inv_yenileme_modu == "pvsyst" else SURE_SONU_DUSUS
    if kdv_orani is None:
        kdv_orani = KDV_ORANI if (is_modeli == "kamu" and inv_yenileme_modu != "pvsyst") else 0.0
    # Ticari (iktisadi işletme) KDV'yi indirir: öz tüketim tasarrufu KDV hariç birim değerle (0,1200 / 1,20 = 0,1000)
    oztuk_net = oztuk_tarifesi / (1.0 + KDV_ORANI) if is_modeli == "ticari" else oztuk_tarifesi
    bess_cevrim = BESS_YILLIK_CEVRIM if bess_cevrim is None else float(bess_cevrim)
    i_eff = iskonto  # %100 öz kaynak (borçsuz proje): öz kaynak sermaye maliyeti
    oran = kwp / CAP_FULL
    inv = invertor_sec(kwp)
    k = capex_carpan * (1.0 + kdv_orani)

    # 1. CAPEX KIRILIMI
    capex_modul = panels * 120.00 * k
    capex_sehpa = panels * 41.50 * k
    capex_modul_kurulum = panels * 30.65 * k
    capex_inv_ekipman = inv["ekipman"] * k
    capex_inv_kurulum = inv["kurulum"] * k

    capex_etut = 9000.00 * k                    # Mühendislik + ruhsat + ekonomik analiz
    capex_izleme_olcum = 3000.00 * k            # İzleme ekranı + piranometre
    capex_ayar_sevkiyat_baz = 3500.00 * k       # Ayarlamalar + sevkiyat sabit payı
    capex_sebeke_baz = 5000.00 * k              # Şebeke bağlantısı sabit payı
    capex_sabit = capex_etut + capex_izleme_olcum + capex_ayar_sevkiyat_baz + capex_sebeke_baz

    capex_bos_deg = 151500.00 * oran * k        # Donatı + kablo + bağlantı kutusu + parafudr
    capex_sebeke_deg = 160000.00 * oran * k     # Şebeke bağlantısı kapasiteye bağlı pay
    capex_cati_haz = 85000.00 * oran * k        # Çatı hazırlığı / iskele / statik düzenleme
    capex_sevkiyat_deg = 10000.00 * oran * k
    capex_sigorta_kur = 1500.00 * oran * k
    capex_diger_deg = capex_bos_deg + capex_sebeke_deg + capex_cati_haz + capex_sevkiyat_deg + capex_sigorta_kur

    capex_pv = (capex_sabit + capex_inv_ekipman + capex_inv_kurulum + capex_modul + capex_sehpa
                + capex_modul_kurulum + capex_diger_deg)
    capex_bess = bess_kwh * bess_birim_fiyat * (1.0 + kdv_orani)
    capex_toplam = capex_pv + capex_bess

    # 2. OPEX (tam kampüste 1. yıl = 2.500 sabit + 29.778 değişken = 32.278 €)
    opex_sabit = 2500.00 * opex_carpan * (1.0 + kdv_orani)
    opex_deg = 29778.00 * oran * opex_carpan * (1.0 + kdv_orani)
    opex_bess = capex_bess * BESS_OPEX_ORANI
    opex_y1 = opex_sabit + opex_deg + opex_bess

    # 3. ENERJİ: üretim, öz tüketim, şebekeye satış
    uretim_y1 = GEN_FULL * oran * verim_carpan
    x_enerji = uretim_y1 / GEN_FULL
    emax_ = E_MAX_DAY if emax is None else float(emax)
    k_sat = K_SAT if emax is None else k_sat_hesapla(emax_)
    if yuk_profili == "sentetik":
        esolar_baz = min(uretim_y1 * 0.95, emax_ * (1.0 - np.exp(-k_sat * x_enerji)))
        euser_yil = EUSER_PVSYST
    elif yuk_profili == "fatura2025":
        esolar_baz, euser_yil = aylik_olcekli_oz_tuketim(x_enerji, emax_, k_sat)
    else:
        raise ValueError("yuk_profili 'sentetik' veya 'fatura2025' olmalıdır")
    egrid_baz = max(0.0, uretim_y1 - esolar_baz)

    if bess_kwh > 0 and egrid_baz > 0:
        rte, dod, yillik_cevrim = BESS_RTE, BESS_DOD, bess_cevrim
        max_depolanan = bess_kwh * dod * yillik_cevrim
        gece_ihtiyaci = max(0.0, euser_yil - esolar_baz)
        kaydirilan_giris = min(egrid_baz, max_depolanan, gece_ihtiyaci / rte)
        esolar_y1 = esolar_baz + kaydirilan_giris * rte
        egrid_y1 = egrid_baz - kaydirilan_giris
    else:
        esolar_y1 = esolar_baz
        egrid_y1 = egrid_baz

    # 4. YILLIK AKIŞLAR
    satis_y10 = egrid_y1 * satis_tarifesi * ((1.0 - BOZUNUM) ** (ALIM_SURESI - 1)) * ((1.0 + satis_artis) ** (ALIM_SURESI - 1))
    amort_ilk, _ = amortisman_programi(capex_toplam, VUK_OMUR, amortisman_yontemi)

    yillar = list(range(1, PROJE_OMRU + 1))
    A = {key: [] for key in ("uretim", "esolar", "egrid", "satis", "tasarruf", "ppa", "fatura", "univ",
                             "opex", "reinv", "gelir", "vo")}
    for yil in yillar:
        f_enf = (1.0 + ENFLASYON) ** (yil - 1)
        f_boz = (1.0 - BOZUNUM) ** (yil - 1)
        if yil <= ALIM_SURESI:
            satis = egrid_y1 * satis_tarifesi * f_boz * ((1.0 + satis_artis) ** (yil - 1))
        else:
            satis = satis_y10 * (1.0 - sure_sonu_dusus) * ((1.0 - BOZUNUM) ** (yil - ALIM_SURESI))
        fatura = esolar_y1 * oztuk_net * f_boz * ((1.0 + oztuk_artis) ** (yil - 1))
        if is_modeli == "esco":
            ppa_yatirimci = ppa_fiyati / (1.0 + KDV_ORANI)  # ESCO KDV'yi indirir; ETÜ KDV dâhil ppa_fiyati öder
            ppa = esolar_y1 * f_boz * ppa_yatirimci * f_enf
            tasarruf = 0.0
            univ = fatura - (esolar_y1 * f_boz * ppa_fiyati * f_enf)
        else:
            ppa = 0.0
            tasarruf = fatura
            univ = 0.0

        opex = opex_y1 * f_enf
        reinv = 0.0
        if inv_yenileme_modu == "pvsyst":
            if yil in (12, 25):
                opex += (capex_inv_ekipman / 12.0) * f_enf
        else:
            if yil == 12:
                reinv += (capex_inv_ekipman + capex_inv_kurulum) * f_enf
        if bess_kwh > 0 and yil == BESS_YENILEME_YILI:
            reinv += capex_bess * BESS_YENILEME_ORANI * f_enf

        gelir = satis + tasarruf + ppa
        A["uretim"].append(uretim_y1 * f_boz)
        A["esolar"].append(esolar_y1 * f_boz)
        A["egrid"].append(egrid_y1 * f_boz)
        A["satis"].append(satis)
        A["tasarruf"].append(tasarruf)
        A["ppa"].append(ppa)
        A["fatura"].append(fatura)
        A["univ"].append(univ)
        A["opex"].append(opex)
        A["reinv"].append(reinv)
        A["gelir"].append(gelir)
        A["vo"].append(gelir - opex - reinv)

    # 5. AMORTİSMAN (ilk yatırım 1–10. yıl; her yeniden yatırım — 12. yıl invertör, 15. yıl BESS — gerçekleştiği
    #    yıldan itibaren 10 yıl, proje ömrüyle sınırlı)
    amort = [0.0] * PROJE_OMRU
    for t in range(min(VUK_OMUR, PROJE_OMRU)):
        amort[t] += amort_ilk[t]
    for t0, tutar in enumerate(A["reinv"]):
        if tutar > 0:
            amort_re, _ = amortisman_programi(tutar, VUK_OMUR, amortisman_yontemi)
            for j, p in enumerate(amort_re):
                if t0 + j < PROJE_OMRU:
                    amort[t0 + j] += p

    # 6. KURUMLAR VERGİSİ (KVK Md. 9, 5 yıllık zarar mahsubu)
    if vergi_orani > 0:
        ham = [A["gelir"][t] - A["opex"][t] - amort[t] for t in range(PROJE_OMRU)]
        vergi_det = kvk_vergi_hesapla(ham, vergi_orani)
        ham_amortsiz = [A["gelir"][t] - A["opex"][t] for t in range(PROJE_OMRU)]
        vergi_amortsiz = [v[3] for v in kvk_vergi_hesapla(ham_amortsiz, vergi_orani)]
    else:
        ham = [0.0] * PROJE_OMRU
        vergi_det = [(0.0, 0.0, 0.0, 0.0)] * PROJE_OMRU
        vergi_amortsiz = [0.0] * PROJE_OMRU

    # 7. NAKİT AKIŞI VE METRİKLER
    nakit = [-capex_toplam]
    nakit_vo = [-capex_toplam]
    tablo = [{
        "Yıl": 0, "Üretim (kWh)": 0.0, "Öz Tüketim (kWh)": 0.0, "Şebekeye Satış (kWh)": 0.0,
        "Elektrik Satışı": 0.0, "Öz Tüketim Tasarrufu": 0.0, "PPA Geliri": 0.0,
        "Fatura Değeri (Tarife)": 0.0, "Üniversite Net Tasarrufu": 0.0,
        "Öz Kaynak": capex_toplam, "İşletme Gideri": 0.0, "Yenileme Yatırımı": 0.0,
        "Amortisman Payı": 0.0, "Mahsup Edilen Zarar": 0.0, "Vergiye Tabi Gelir": 0.0,
        "Vergiler": 0.0, "Net Kâr": 0.0, "Vergi Öncesi N.A.": -capex_toplam,
        "Yıllık Net Nakit Akışı": -capex_toplam, "İskontolu Nakit Akışı": -capex_toplam,
        "Birikmiş İskontolu Kâr": -capex_toplam, "Birikmiş Basit Nakit": -capex_toplam, "% İtfa": 0.0
    }]
    gsd = 0.0
    msd = capex_toplam
    kum_isk = -capex_toplam
    kum_basit = -capex_toplam
    gos_isk = gos_basit = None
    pv_uretim_i = 0.0
    pv_maliyet_i = capex_toplam
    vergi_kalkani_top = vergi_kalkani_pv = 0.0
    univ_nbd = 0.0
    suresi_dolan_top = 0.0

    for idx, yil in enumerate(yillar):
        matrah, mahsup, dolan, vergi = vergi_det[idx]
        suresi_dolan_top += dolan
        vo = A["vo"][idx]
        net = vo - vergi
        nakit_vo.append(vo)
        nakit.append(net)

        df_eff = 1.0 / ((1.0 + i_eff) ** yil)
        df_i = 1.0 / ((1.0 + iskonto) ** yil)
        gsd += A["gelir"][idx] * df_eff
        msd += (A["opex"][idx] + A["reinv"][idx] + vergi) * df_eff
        pv_uretim_i += A["uretim"][idx] * df_i
        pv_maliyet_i += (A["opex"][idx] + A["reinv"][idx]) * df_i
        kalkan = max(0.0, vergi_amortsiz[idx] - vergi)
        vergi_kalkani_top += kalkan
        vergi_kalkani_pv += kalkan * df_eff
        univ_nbd += A["univ"][idx] * df_i

        isk_na = net * df_eff
        onceki_isk = kum_isk
        kum_isk += isk_na
        if gos_isk is None and kum_isk >= 0:
            gos_isk = (yil - 1) + abs(onceki_isk) / (kum_isk - onceki_isk)
        onceki_basit = kum_basit
        kum_basit += net
        if gos_basit is None and kum_basit >= 0:
            gos_basit = (yil - 1) + abs(onceki_basit) / (kum_basit - onceki_basit)

        if detay:
            tablo.append({
                "Yıl": yil, "Üretim (kWh)": A["uretim"][idx], "Öz Tüketim (kWh)": A["esolar"][idx],
                "Şebekeye Satış (kWh)": A["egrid"][idx],
                "Elektrik Satışı": A["satis"][idx], "Öz Tüketim Tasarrufu": A["tasarruf"][idx],
                "PPA Geliri": A["ppa"][idx], "Fatura Değeri (Tarife)": A["fatura"][idx],
                "Üniversite Net Tasarrufu": A["univ"][idx],
                "Öz Kaynak": 0.0, "İşletme Gideri": A["opex"][idx], "Yenileme Yatırımı": A["reinv"][idx],
                "Amortisman Payı": amort[idx], "Mahsup Edilen Zarar": mahsup,
                "Vergiye Tabi Gelir": matrah, "Vergiler": vergi,
                "Net Kâr": A["satis"][idx] + A["ppa"][idx] - A["opex"][idx] - vergi,
                "Vergi Öncesi N.A.": vo, "Yıllık Net Nakit Akışı": net, "İskontolu Nakit Akışı": isk_na,
                "Birikmiş İskontolu Kâr": kum_isk, "Birikmiş Basit Nakit": kum_basit,
                "% İtfa": (kum_isk + capex_toplam) / capex_toplam * 100.0
            })

    nbd = gsd - msd
    ap_25 = faktor_a_p(i_eff, PROJE_OMRU)
    lcoe = pv_maliyet_i / pv_uretim_i if pv_uretim_i > 0 else 0.0

    return {
        "is_modeli": is_modeli, "vergi_orani": vergi_orani, "iskonto": iskonto, "iskonto_eff": i_eff,
        "kdv_orani": kdv_orani, "yuk_profili": yuk_profili, "emax": emax_, "euser_yil": euser_yil,
        "bess_cevrim": bess_cevrim, "esolar_baz": esolar_baz,
        "sure_sonu_dusus": sure_sonu_dusus,
        "inv_yenileme_modu": inv_yenileme_modu,
        "oran": oran, "inv_sayisi": inv["adet"], "inv_dagilim": inv["dagilim"],
        "inv_toplam_kw": inv["toplam_kw"], "dc_ac": inv["dc_ac"],
        "capex_toplam": capex_toplam, "capex_pv": capex_pv, "capex_bess": capex_bess,
        "capex_sabit": capex_sabit, "capex_modul": capex_modul, "capex_sehpa": capex_sehpa,
        "capex_modul_kurulum": capex_modul_kurulum, "capex_inv_ekipman": capex_inv_ekipman,
        "capex_inv_kurulum": capex_inv_kurulum, "capex_bos_deg": capex_bos_deg,
        "capex_sebeke": capex_sebeke_baz + capex_sebeke_deg, "capex_cati_haz": capex_cati_haz,
        "capex_etut": capex_etut, "capex_izleme_olcum": capex_izleme_olcum,
        "capex_sevkiyat_ayar": capex_ayar_sevkiyat_baz + capex_sevkiyat_deg,
        "capex_sigorta_kur": capex_sigorta_kur,
        "ozgul_capex": capex_toplam / (kwp * 1000.0), "ozgul_capex_pv": capex_pv / (kwp * 1000.0),
        "opex_y1": opex_y1, "opex_sabit": opex_sabit, "opex_deg": opex_deg, "opex_bess": opex_bess,
        "ort_opex_enf": float(np.mean(A["opex"])),
        "toplam_yenileme": float(sum(A["reinv"])),
        "uretim_y1": uretim_y1, "esolar_y1": esolar_y1, "egrid_y1": egrid_y1,
        "oztuketim_orani": (esolar_y1 / uretim_y1 * 100.0) if uretim_y1 > 0 else 0.0,
        "gsd": gsd, "msd": msd, "nbd": nbd, "ngd": nbd * faktor_f_p(i_eff, PROJE_OMRU),
        "edyg": gsd * ap_25, "edym": msd * ap_25, "edyk": nbd * ap_25, "lcoe": lcoe,
        "lcoe_kdv_haric": lcoe / (1.0 + kdv_orani),
        "ivo": iko_hesapla(nakit) if iko else None, "ivo_vo": iko_hesapla(nakit_vo) if iko else None,
        "isaret_degisimi": isaret_degisimi(nakit),
        "roi": (nbd / capex_toplam) * 100.0 if capex_toplam > 0 else 0.0,
        "gos_isk": gos_isk, "gos_basit": gos_basit,
        "vergi_kalkani_top": vergi_kalkani_top, "vergi_kalkani_pv": vergi_kalkani_pv,
        "toplam_vergi": float(sum(v[3] for v in vergi_det)), "suresi_dolan_zarar": suresi_dolan_top,
        "univ_nbd": univ_nbd, "univ_toplam": float(sum(A["univ"])),
        "nakit_akislari": nakit, "nakit_akislari_vo": nakit_vo, "yillik": A,
        "tablo": pd.DataFrame(tablo) if detay else None
    }


def koalisyon_degerleri(kwp_listesi, panel_listesi, **kw):
    """Tüm bina alt kümeleri (2^n − 1 koalisyon) için bütünleşik NBD, CAPEX ve kurulu gücü hesaplar.
    Sabit maliyetler ve invertör seçimi her koalisyon için yeniden kurulduğundan CAPEX toplamsal değildir."""
    n = len(kwp_listesi)
    nbd = np.zeros(1 << n)
    capex = np.zeros(1 << n)
    kwp = np.zeros(1 << n)
    for m in range(1, 1 << n):
        k = sum(kwp_listesi[i] for i in range(n) if m >> i & 1)
        p = sum(panel_listesi[i] for i in range(n) if m >> i & 1)
        r = simulasyon_hesapla(k, p, detay=False, iko=False, **kw)
        nbd[m], capex[m], kwp[m] = r["nbd"], r["capex_toplam"], k
    return {"n": n, "nbd": nbd, "capex": capex, "kwp": kwp}


def shapley_hesapla(bina_adlari, kwp_listesi, panel_listesi, koal=None, **kw):
    """Bina koalisyonlarının bütünleşik NBD'si v(S) üzerinden tam Shapley değerleri, son-giren marjinal
    katkılar ve tekil kurulum NBD'leri. Toplam Shapley = v(tüm binalar)."""
    if koal is None:
        koal = koalisyon_degerleri(kwp_listesi, panel_listesi, **kw)
    n = len(bina_adlari)
    tam = (1 << n) - 1
    v = koal["nbd"]
    fakt = [math.factorial(i) for i in range(n + 1)]
    pop = [bin(m).count("1") for m in range(1 << n)]
    phi = np.zeros(n)
    for i in range(n):
        bit = 1 << i
        for m in range(1 << n):
            if m & bit:
                continue
            s = pop[m]
            phi[i] += fakt[s] * fakt[n - s - 1] / fakt[n] * (v[m | bit] - v[m])
    son_giren = [v[tam] - v[tam ^ (1 << i)] for i in range(n)]
    tekil = [v[1 << i] for i in range(n)]
    return {"shapley": list(phi), "son_giren": son_giren, "tekil": tekil, "v_tam": float(v[tam])}


def maske_binalar(maske, bina_adlari):
    return [b for i, b in enumerate(bina_adlari) if maske >> i & 1]


def butce_optimizasyonu(koal, butce, amac="nbd", topsis_c=None, kwp_listesi=None, lam=0.7):
    """0-1 sermaye tayınlaması: CAPEX(S) <= bütçe koşulunda amaç fonksiyonunu en büyükleyen bina kümesi S,
    2^n − 1 koalisyonun tam taranmasıyla (kesin çözüm) bulunur.
    amac = "nbd"     -> max NBD(S)
    amac = "bilesik" -> max ω·NBD(S)/NBD_maks + (1−ω)·Σ_{i∈S} C_i·kWp_i / Σ_tüm C_i·kWp_i (C_i: TOPSIS yakınlık katsayısı)"""
    n = koal["n"]
    maskeler = np.arange(1, 1 << n)
    uygun = maskeler[koal["capex"][1:] <= butce + 1e-6]
    if len(uygun) == 0:
        return None
    if amac == "bilesik" and topsis_c is not None:
        agirlikli = np.array([topsis_c[i] * kwp_listesi[i] for i in range(n)])
        toplam_ag = agirlikli.sum()
        nbd_maks = max(koal["nbd"].max(), 1e-9)
        skor = np.array([lam * koal["nbd"][m] / nbd_maks
                         + (1 - lam) * sum(agirlikli[i] for i in range(n) if m >> i & 1) / toplam_ag for m in uygun])
    else:
        skor = koal["nbd"][uygun]
    en_iyi = int(uygun[int(np.argmax(skor))])
    return {"maske": en_iyi, "nbd": float(koal["nbd"][en_iyi]), "capex": float(koal["capex"][en_iyi]),
            "kwp": float(koal["kwp"][en_iyi]), "skor": float(np.max(skor)), "uygun_sayisi": int(len(uygun))}


def yakin_optimum_kumeler(koal, butce, tolerans=0.01, bina_adlari=None):
    """Bütçe altında NBD'si en iyi kümenin (1 − tolerans) katından büyük olan tüm alternatif kümeler (tek düzlem ve
    doygunluk eğrisi yaklaşıklıklarının karar üzerindeki etkisini göstermek için). Döndürür: küme sayısı, her binanın
    bu kümelerde yer alma sıklığı ve NBD'ye göre sıralı liste."""
    n = koal["n"]
    bina_adlari = UYGUN_BINALAR if bina_adlari is None else bina_adlari
    maskeler = np.arange(1, 1 << n)
    uygun = maskeler[koal["capex"][1:] <= butce + 1e-6]
    if len(uygun) == 0:
        return None
    nbd_u = koal["nbd"][uygun]
    en_iyi = float(nbd_u.max())
    esik = en_iyi - abs(en_iyi) * tolerans
    secili = uygun[nbd_u >= esik]
    sira = secili[np.argsort(-koal["nbd"][secili])]
    sik = {b: int(sum(1 for m in secili if m >> i & 1)) for i, b in enumerate(bina_adlari)}
    liste = [{"Bina kümesi": ", ".join(maske_binalar(int(m), bina_adlari)), "Bina sayısı": bin(int(m)).count("1"),
              "CAPEX (€)": float(koal["capex"][m]), "NBD (€)": float(koal["nbd"][m]),
              "Optimuma göre fark (%)": (float(koal["nbd"][m]) - en_iyi) / abs(en_iyi) * 100.0} for m in sira]
    return {"sayi": int(len(secili)), "en_iyi_nbd": en_iyi, "esik": esik, "bina_sikligi": sik,
            "liste": pd.DataFrame(liste)}


def etkin_sinir(koal):
    """Bütçe–NBD etkin sınırı: CAPEX'e göre sıralanan koalisyonlarda NBD'yi artıran noktalar."""
    sira = np.argsort(koal["capex"][1:]) + 1
    x, y, m_list = [], [], []
    en_iyi = -np.inf
    for m in sira:
        if koal["nbd"][m] > en_iyi:
            en_iyi = koal["nbd"][m]
            x.append(koal["capex"][m]); y.append(koal["nbd"][m]); m_list.append(int(m))
    return x, y, m_list


# --- RİSK VE DUYARLILIK ---
_f4 = lambda x: f"{x:.4f} €/kWh"
_yuzde0 = lambda x: f"%{x * 100:.0f}"
_yuzde1 = lambda x: f"%{x * 100:.1f}"
_carpan = lambda x: f"{x:.2f}×"
_verim = lambda x: f"{x * OZGUL_VERIM:,.0f} kWh/kWp"
TORNADO_BANTLARI = [
    # (anahtar, etiket, kötümser değer, iyimser değer, gösterim)
    # Öz tüketim ±%20 (KORU) ve satış ±%25 (eski ±%20): EPDK 2016–2026 seviye σ'ları %17 / %22 (Paket 1).
    ("oztuk_tarifesi", "Öz tüketim birim değeri (±%20)", TARIFE_OZTUK_Y1 * 0.80, TARIFE_OZTUK_Y1 * 1.20, _f4),
    ("satis_tarifesi", "Şebekeye satış bedeli (±%25)", TARIFE_SATIS_Y1 * 0.75, TARIFE_SATIS_Y1 * 1.25, _f4),
    # Alım süresi sonrası düşüş %70 / %25 (eski %55 / %20): EPİAŞ PTF güneş yakalama fiyatı (Paket 2).
    ("sure_sonu_dusus", "Alım süresi sonrası düşüş (%70 / %25)", 0.70, 0.25, _yuzde0),
    ("capex_carpan", "CAPEX (−%10 / +%15)", 1.15, 0.90, _carpan),
    ("verim_carpan", f"Özgül verim (P90 / P10, σ = %{SIGMA_VERIM_BAZ * 100:.2f})".replace(".", ","),
     1 - 1.2816 * SIGMA_VERIM_BAZ, 1 + 1.2816 * SIGMA_VERIM_BAZ, _verim),
    ("iskonto", "Sermaye maliyeti, vergi öncesi (±1,5 puan)", 0.090, 0.060, _yuzde1),
    ("oztuk_artis", "Öz tüketim değeri yıllık artışı", 0.00, 0.04, _yuzde1),
    ("opex_carpan", "OPEX (±%20)", 1.20, 0.80, _carpan),
]


def tornado_analizi(taban_kw, ppa_dahil=False):
    """Tek yönlü duyarlılık: her parametre kötümser (alt) ve iyimser (üst) bant değerine çekilirken diğerleri bazda tutulur."""
    bantlar = list(TORNADO_BANTLARI)
    if ppa_dahil:
        p0 = taban_kw.get("ppa_fiyati", PPA_VARSAYILAN)
        bantlar.append(("ppa_fiyati", "İkili anlaşma (PPA) fiyatı (±%15)", p0 * 0.85, p0 * 1.15, _f4))
    taban = simulasyon_hesapla(**{**taban_kw, "detay": False})
    satirlar = []
    for anahtar, etiket, alt, ust, bicim in bantlar:
        r_alt = simulasyon_hesapla(**{**taban_kw, anahtar: alt, "detay": False})
        r_ust = simulasyon_hesapla(**{**taban_kw, anahtar: ust, "detay": False})
        satirlar.append({
            "anahtar": anahtar, "Parametre": etiket,
            "Kötümser değer": bicim(alt), "İyimser değer": bicim(ust),
            "NBD kötümser": r_alt["nbd"], "NBD iyimser": r_ust["nbd"],
            "İKO kötümser": r_alt["ivo"], "İKO iyimser": r_ust["ivo"],
            "NBD salınımı": abs(r_ust["nbd"] - r_alt["nbd"]),
        })
    satirlar.sort(key=lambda s: s["NBD salınımı"], reverse=True)
    return {"taban_nbd": taban["nbd"], "taban_iko": taban["ivo"], "satirlar": satirlar}


def vektorel_iko(nakit):
    """N × T nakit akışı matrisi için satır bazında İKO (ikiye bölme, vektörel). İskontosuz toplamı <= 0 olan satırlar NaN."""
    N, T = nakit.shape
    t = np.arange(T)
    lo = np.full(N, -0.95)
    hi = np.full(N, 5.0)
    for _ in range(80):
        mid = (lo + hi) / 2.0
        npv = (nakit / (1.0 + mid)[:, None] ** t).sum(axis=1)
        poz = npv > 0
        lo = np.where(poz, mid, lo)
        hi = np.where(poz, hi, mid)
    sonuc = (lo + hi) / 2.0
    sonuc[nakit.sum(axis=1) <= 0] = np.nan
    return sonuc


# Monte Carlo varsayılanları — ampirik kalibrasyon (Aralık 2026):
# - sigma_alis %17 / sigma_satis %22 (eski tek σ %15): EPDK 2016–2026 + TCMB EVDS 132 ay, 2022 hariç seviye σ'ları;
#   2022 dahil stres değerleri %23 / %32 (Paket 1). Dağılım kırpılmış normal [0,30; 2,50] olarak korunur (alt kırpma
#   oranı < %0,1; normal sol kuyrukta lognormalden daha ihtiyatlıdır).
# - rho 0,90 (eski 0,70): alış–satış seviye korelasyonu r = 0,92 [%95 GA 0,70–0,98] (Paket 1).
# - sigma_artis 1,5 puan ve artis_ort = ENFLASYON (KORU); seviye–artış çapraz korelasyonu 0 (KORU).
# - dusus Üçgen [0,25; 0,45; 0,70] (eski [0,20; 0,37; 0,55]): EPİAŞ PTF güneş yakalama fiyatı (Paket 2).
MC_VARSAYILAN = {"capex_min": 0.90, "capex_max": 1.15, "sigma_verim": SIGMA_VERIM_BAZ,
                 "sigma_alis": 0.17, "sigma_satis": 0.22, "sigma_artis": 0.015, "artis_ort": ENFLASYON,
                 "rho": 0.90, "sigma_opex": 0.10, "dusus_min": 0.25, "dusus_max": 0.70}


def monte_carlo(taban_kw, n=5000, seed=42, **dagilim):
    """Korelasyonlu Monte Carlo. Belirsiz girdiler:
    CAPEX çarpanı ~ PERT(min, 1, max); özgül verim ~ N(1, σ_verim); OPEX ~ N(1, σ_opex);
    alım süresi sonrası düşüş ~ Üçgen(min, SURE_SONU_DUSUS, max);
    öz tüketim seviyesi ~ N(1, σ_alış), satış seviyesi ~ N(1, σ_satış) (her ikisi [0,30; 2,50] aralığında kırpılır) ve
    [öz tüketim artışı, satış artışı] ~ N(artis_ort, σ_artış) ikilileri, ρ korelasyonlu çok değişkenli normalden
    Cholesky ayrıştırmasıyla çekilir. İskonto oranı ve PPA (sözleşme) sabit tutulur.
    Geriye dönük uyumluluk: sigma_tarife verilirse sigma_alis ve sigma_satis'in ikisine de atanır."""
    dagilim = dict(dagilim)
    if "sigma_tarife" in dagilim:
        s = dagilim.pop("sigma_tarife")
        dagilim["sigma_alis"] = dagilim["sigma_satis"] = s
    d = {**MC_VARSAYILAN, **dagilim}
    rng = np.random.default_rng(seed)
    a, b = d["capex_min"], d["capex_max"]
    alfa = 1.0 + 4.0 * (1.0 - a) / (b - a)
    beta = 1.0 + 4.0 * (b - 1.0) / (b - a)
    capex = a + rng.beta(alfa, beta, n) * (b - a)
    verim = np.clip(rng.normal(1.0, d["sigma_verim"], n), 0.70, 1.30)
    opex = np.clip(rng.normal(1.0, d["sigma_opex"], n), 0.50, 1.60)
    dusus = rng.triangular(d["dusus_min"], SURE_SONU_DUSUS, d["dusus_max"], n)
    rho = d["rho"]
    kor = np.array([[1.0, rho, 0.0, 0.0], [rho, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, rho], [0.0, 0.0, rho, 1.0]])
    L = np.linalg.cholesky(kor)
    Z = rng.standard_normal((n, 4)) @ L.T
    oz_sev = np.clip(1.0 + d["sigma_alis"] * Z[:, 0], 0.30, 2.50)
    sat_sev = np.clip(1.0 + d["sigma_satis"] * Z[:, 1], 0.30, 2.50)
    oz_art = d["artis_ort"] + d["sigma_artis"] * Z[:, 2]
    sat_art = d["artis_ort"] + d["sigma_artis"] * Z[:, 3]

    oz0 = taban_kw.get("oztuk_tarifesi", TARIFE_OZTUK_Y1)
    sat0 = taban_kw.get("satis_tarifesi", TARIFE_SATIS_Y1)
    nbd = np.empty(n)
    gos = np.full(n, np.nan)
    nakit = np.empty((n, PROJE_OMRU + 1))
    for j in range(n):
        r = simulasyon_hesapla(**{**taban_kw, "capex_carpan": capex[j], "verim_carpan": verim[j], "opex_carpan": opex[j],
                                  "sure_sonu_dusus": dusus[j], "oztuk_tarifesi": oz0 * oz_sev[j],
                                  "satis_tarifesi": sat0 * sat_sev[j], "oztuk_artis": oz_art[j], "satis_artis": sat_art[j],
                                  "detay": False, "iko": False})
        nbd[j] = r["nbd"]
        nakit[j] = r["nakit_akislari"]
        if r["gos_isk"] is not None:
            gos[j] = r["gos_isk"]
    iko = vektorel_iko(nakit)
    girdiler = pd.DataFrame({"CAPEX çarpanı": capex, "Özgül verim çarpanı": verim, "OPEX çarpanı": opex,
                             "Alım süresi sonrası düşüş": dusus, "Öz tüketim değeri seviyesi": oz_sev,
                             "Satış bedeli seviyesi": sat_sev, "Öz tüketim değeri artışı": oz_art,
                             "Satış bedeli artışı": sat_art})
    spearman = girdiler.rank().corrwith(pd.Series(nbd).rank(), method="pearson")
    return {"nbd": nbd, "iko": iko, "gos": gos, "spearman": spearman.sort_values(key=np.abs, ascending=False),
            "gercek_rho": float(np.corrcoef(oz_sev, sat_sev)[0, 1]), "n": n, "seed": seed, "dagilim": d,
            "kirpma_orani": float(np.mean((oz_sev <= 0.30) | (sat_sev <= 0.30)))}


def mc_ozet(mc):
    nbd, iko, gos = mc["nbd"], mc["iko"], mc["gos"]
    yuzde = lambda x, q: float(np.nanpercentile(x, q)) if np.isfinite(x).any() else float("nan")
    gos_dolu = np.where(np.isnan(gos), 99.0, gos)  # 25 yılda geri dönmeyen çekilişler: "> 25 yıl" olarak gösterilir
    iko_dolu = np.where(np.isnan(iko), -1.0, iko)
    ozet = {"p_zarar": float(np.mean(nbd < 0)), "nbd_ort": float(np.mean(nbd)), "nbd_std": float(np.std(nbd)),
            "p_zarar_se": float(np.sqrt(np.mean(nbd < 0) * (1.0 - np.mean(nbd < 0)) / len(nbd))),
            "p_gos_25": float(np.mean(np.isnan(gos)))}
    for q in (5, 10, 50, 90, 95):
        ozet[f"nbd_p{q}"] = yuzde(nbd, q)
        ozet[f"iko_p{q}"] = yuzde(iko_dolu, q)
        ozet[f"gos_p{q}"] = float(np.percentile(gos_dolu, q))
    return ozet


# --- ÇOK KRİTERLİ KARAR VERME (AHP + TOPSIS) ---
KRITERLER = ["Ekonomik katkı (Shapley €/kWp)", "Çatı/statik uygunluk ve kalan ömür",
             "Bakım erişimi ve iş güvenliği", "Gölgelenme / yüzey kalitesi"]
AHP_KARSILASTIRMA = np.array([
    [1.0, 2.0, 3.0, 3.0],
    [1 / 2, 1.0, 2.0, 2.0],
    [1 / 3, 1 / 2, 1.0, 1.0],
    [1 / 3, 1 / 2, 1.0, 1.0],
])
# Başlangıç nitel skorları (1 = zayıf, 5 = çok iyi): çatı notlarına dayalı ön değerlendirmedir,
# uzman değerlendirmesiyle (Yapı İşleri, iş güvenliği birimi) güncellenmelidir.
NITEL_BASLANGIC = {
    "Mühendislik Fakültesi": (4, 3, 4), "Kütüphane": (4, 3, 3), "Rektörlük": (3, 2, 3),
    "Garaj": (5, 5, 5), "YÜTAM": (5, 4, 5), "Sağlık Bilimleri Fakültesi": (3, 3, 3),
    "Konukevi": (3, 4, 3), "Yemekhane": (3, 3, 3), "Yaşam Merkezi": (3, 3, 3),
    "İktisadi ve İdari Bilimler Fakültesi": (3, 2, 3), "Fen ve Spor Bilimleri Fakültesi": (3, 3, 4),
}


def ahp_agirliklari(A):
    """Temel özvektör yöntemiyle AHP ağırlıkları ve tutarlılık oranı (CR = CI / RI)."""
    deger, vektor = np.linalg.eig(A)
    k = int(np.argmax(deger.real))
    w = np.abs(vektor[:, k].real)
    w = w / w.sum()
    n = A.shape[0]
    lam = float(deger.real[k])
    ci = (lam - n) / (n - 1)
    ri = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32}[n]
    return w, (ci / ri if ri > 0 else 0.0), lam


def pozitif_otele(X, pay=0.01):
    """TOPSIS vektör normalizasyonu pozitif ölçüt değerleri gerektirir. En küçük değeri <= 0 olan sütun,
    x' = x − min + pay·(maks − min) ile doğrusal olarak ötelenir (sıra ve aralık oranları korunur; aralık sıfırsa
    sütun 1'e sabitlenir). Tümü pozitif sütunlar değişmez. Örn. Ticari/ESCO modelinde negatif Shapley €/kWp."""
    X = np.array(X, dtype=float, copy=True)
    for j in range(X.shape[1]):
        mn, mx = X[:, j].min(), X[:, j].max()
        if mn <= 0:
            X[:, j] = (X[:, j] - mn + pay * (mx - mn)) if mx > mn else 1.0
    return X


def topsis(X, w, fayda=None):
    """TOPSIS: vektör normalizasyonu, ağırlıklandırma, ideal ve negatif ideal çözüme uzaklık, yakınlık katsayısı C_i."""
    X = pozitif_otele(X)
    w = np.asarray(w, dtype=float) / np.sum(w)
    fayda = np.ones(X.shape[1], dtype=bool) if fayda is None else np.asarray(fayda)
    norm = np.sqrt((X ** 2).sum(axis=0))
    norm[norm == 0] = 1.0
    V = X / norm * w
    ideal = np.where(fayda, V.max(axis=0), V.min(axis=0))
    negatif = np.where(fayda, V.min(axis=0), V.max(axis=0))
    d_pos = np.sqrt(((V - ideal) ** 2).sum(axis=1))
    d_neg = np.sqrt(((V - negatif) ** 2).sum(axis=1))
    return d_neg / np.where(d_pos + d_neg == 0, 1.0, d_pos + d_neg)


AHP_W, AHP_CR, AHP_LAMBDA = ahp_agirliklari(AHP_KARSILASTIRMA)


# --- SOSYAL NBD ---
def sosyal_nbd(res, karbon, karbon_fiyati, karbon_artis=ENFLASYON, yekg_fiyati=0.0, iskonto=None, mod="karbon"):
    """Kısmi sosyal NBD. Çevresel nitelik iki yoldan yalnızca biriyle değerlendirilir (δ ∈ {0, 1}):
      mod = "karbon" (δ = 1): NBD_sos = NBD_fin + Σ önlenen_y · p · (1+g)^(y−1) / (1+r)^y − LCE · p   (LCE t = 0'da)
      mod = "yekg"   (δ = 0): NBD_sos = NBD_fin + Σ E_teslim,y · p_YEKG · (1+π)^(y−1) / (1+r)^y
    YEK-G belgesi satıldığında yenilenebilir nitelik alıcıya geçer; aynı enerji için gölge karbon değeri ayrıca
    yazılmaz (çifte sayım önlenir). Diğer yolun bugünkü değeri bilgi amaçlı hesaplanır ama toplama eklenmez.
    Finansal NBD değişmez. r: modelin iskonto oranı (vergili modellerde vergi sonrası SM)."""
    if mod not in ("karbon", "yekg"):
        raise ValueError("mod 'karbon' veya 'yekg' olmalıdır")
    r = res["iskonto_eff"] if iskonto is None else iskonto
    karbon_bd = sum(q * karbon_fiyati * (1.0 + karbon_artis) ** (t - 1) / (1.0 + r) ** t
                    for t, q in enumerate(karbon["yillik_onlenen"], start=1))
    lce_maliyeti = karbon["toplam_lce"] * karbon_fiyati
    teslim = [a + b for a, b in zip(res["yillik"]["esolar"], res["yillik"]["egrid"])]
    yekg_bd = sum(u / 1000.0 * yekg_fiyati * (1.0 + ENFLASYON) ** (t - 1) / (1.0 + r) ** t
                  for t, u in enumerate(teslim, start=1))
    delta = 1 if mod == "karbon" else 0
    sosyal = res["nbd"] + delta * (karbon_bd - lce_maliyeti) + (1 - delta) * yekg_bd
    return {"finansal": res["nbd"], "karbon_bd": karbon_bd, "lce_maliyeti": lce_maliyeti, "yekg_bd": yekg_bd,
            "mod": mod, "delta": delta, "sosyal": sosyal}


def nbd_esigi(parametre, alt, ust, taban_kw):
    """NBD(parametre) = 0 eşiğini ikiye bölme ile bulur. Aralıkta işaret değişmezse (None, NBD_alt, NBD_ust)."""
    def g(x):
        return simulasyon_hesapla(**{**taban_kw, parametre: x, "detay": False})["nbd"]
    g_alt, g_ust = g(alt), g(ust)
    if g_alt * g_ust > 0:
        return None, g_alt, g_ust
    lo, hi = alt, ust
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if (g(mid) > 0) == (g_alt > 0):
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0, g_alt, g_ust


def basabas_analizi(res):
    """Vergi öncesi (SM = i) eşdeğer yıllık bazda başabaş analizi. Tüm büyüklükler iskontolu tutarların
    A/P faktörüyle yıllıklaştırılmış eşdeğerleridir; böylece pay ve payda aynı tabandadır."""
    i = res["iskonto"]
    A = res["yillik"]
    ap = faktor_a_p(i, PROJE_OMRU)
    df = [1.0 / ((1.0 + i) ** t) for t in range(1, PROJE_OMRU + 1)]
    q_eq = sum(q * d for q, d in zip(A["uretim"], df)) * ap
    edyg = sum(g * d for g, d in zip(A["gelir"], df)) * ap
    edym = (res["capex_toplam"] + sum((o + r) * d for o, r, d in zip(A["opex"], A["reinv"], df))) * ap
    p = edyg / q_eq if q_eq > 0 else 0.0
    d_degisken = 0.0  # kurulu tesiste maliyetler üretim miktarından bağımsızdır
    s_sabit = edym
    q_bbn = s_sabit / (p - d_degisken) if p > d_degisken else float("inf")
    return {"q_eq": q_eq, "edyg": edyg, "edym": edym, "p": p, "d": d_degisken, "S": s_sabit,
            "q_bbn": q_bbn, "r_bbn": q_bbn * p,
            "emniyet_marji": (q_eq - q_bbn) / q_eq * 100.0 if q_eq > 0 else 0.0}


def invertor_yenileme_vergi_analizi(inv_p, degerlendirme_yili, eski_yillik_masraf, yeni_yillik_masraf,
                                    piyasa_hurda_orani, vergi_orani, i_vo, n_analiz=12):
    """Mevcut invertör grubunu elde tutma ile aday invertörle yenileme kararını vergi öncesi ve vergi sonrası
    (sermaye kaybı/kazancı ve amortisman kalkanı dahil) Artımlı İKO ve EDYM ile karşılaştırır. Ana modelle tutarlı
    olarak vergi sonrası EDYM de öz kaynak sermaye maliyetiyle (i) hesaplanır.
    Aday invertörün EDYM'si ve analiz ufku aynı ekonomik ömür (n_analiz) ile hesaplanır."""
    ap_eski_ilk = inv_p / VUK_OMUR
    birikmis_ap = min(degerlendirme_yili, VUK_OMUR) * ap_eski_ilk
    dd_eski = max(0.0, inv_p - birikmis_ap)
    kalan_vuk_yil = max(0, VUK_OMUR - degerlendirme_yili)
    piyasa_eski_t0 = inv_p * piyasa_hurda_orani
    ap_yeni = inv_p / VUK_OMUR

    cf_a_vo = [-piyasa_eski_t0] + [-eski_yillik_masraf] * n_analiz
    cf_b_vo = [-inv_p] + [-yeni_yillik_masraf] * n_analiz
    fark_vo = [b - a for a, b in zip(cf_a_vo, cf_b_vo)]
    delta_ivo_vo = iko_hesapla(fark_vo)
    edym_a_vo = piyasa_eski_t0 * faktor_a_p(i_vo, n_analiz) + eski_yillik_masraf
    edym_b_vo = inv_p * faktor_a_p(i_vo, n_analiz) + yeni_yillik_masraf

    i_vs = i_vo  # %100 öz kaynak: vergi sonrası akışlar da öz kaynak sermaye maliyetiyle indirgenir (borç kalkanı yok)
    sermaye_farki = dd_eski - piyasa_eski_t0
    vergi_etkisi_t0 = sermaye_farki * vergi_orani
    vsd_eski_t0 = piyasa_eski_t0 + vergi_etkisi_t0

    cf_a_vs = [-vsd_eski_t0]
    for t in range(1, n_analiz + 1):
        ap_t = ap_eski_ilk if t <= kalan_vuk_yil else 0.0
        cf_a_vs.append(-(eski_yillik_masraf - (eski_yillik_masraf + ap_t) * vergi_orani))
    cf_b_vs = [-inv_p]
    for t in range(1, n_analiz + 1):
        ap_t = ap_yeni if t <= VUK_OMUR else 0.0
        cf_b_vs.append(-(yeni_yillik_masraf - (yeni_yillik_masraf + ap_t) * vergi_orani))
    fark_vs = [b - a for a, b in zip(cf_a_vs, cf_b_vs)]
    delta_ivo_vs = iko_hesapla(fark_vs)
    msd_a_vs = sum(-c / ((1.0 + i_vs) ** t) for t, c in enumerate(cf_a_vs))
    msd_b_vs = sum(-c / ((1.0 + i_vs) ** t) for t, c in enumerate(cf_b_vs))

    return {
        "dd_eski": dd_eski, "piyasa_eski_t0": piyasa_eski_t0, "kalan_vuk_yil": kalan_vuk_yil,
        "sermaye_farki": sermaye_farki, "vergi_etkisi_t0": vergi_etkisi_t0, "vsd_eski_t0": vsd_eski_t0,
        "i_vs": i_vs, "delta_ivo_vo": delta_ivo_vo, "delta_ivo_vs": delta_ivo_vs,
        "edym_a_vo": edym_a_vo, "edym_b_vo": edym_b_vo,
        "edym_a_vs": msd_a_vs * faktor_a_p(i_vs, n_analiz), "edym_b_vs": msd_b_vs * faktor_a_p(i_vs, n_analiz),
    }


def karbon_bilancosu(res, bess_kwh, ogrenci=OGRENCI_SAYISI, ef_oz=None, ef_veris=None, ef_kapsam2=None,
                     inv_lce_kg_per_kw=INV_LCE_KG_PER_KW):
    """PVsyst VC2 LCE kalemlerinin kapasiteye ölçeklenmesi ve bozunumlu karbon göstergeleri (tCO2).

    İki ayrı resmî ETKB-EVÇED 2024 emisyon faktörü kullanılır:
      - Kapsam 2 envanter azaltımı (GHG Protokolü, konum bazlı): yalnızca öz tüketilen enerji ×
        EMISYON_KAPSAM2 (0,462 tCO2-eşd./MWh, dağıtım hattı tüketim noktası). Kurumun envanterini azaltır.
      - Proje bazlı kaçınılan emisyon: şebekeye teslim edilen tüm enerji (öz tüketim + veriş) ×
        EMISYON_BIRLESIK_MARJ (0,6422 tCO2/MWh, güneş-rüzgâr birleşik marjı). CPBT, net azaltım ve Sosyal NBD
        bu büyüklükle hesaplanır; kurum envanterinden ayrıca düşülmez.
    Duyarlılık için ef_oz (öz tüketilen enerjinin kaçınılan emisyon faktörü) ve ef_veris (verişin faktörü) ayrı
    verilebilir: muhafazakâr alt sınır ef_oz = ef_veris = 0,462; ayrışık senaryo ef_oz = 0,462, ef_veris = 0,6422.
    BESS seçildiğinde batarya dönüşüm kaybı teslim edilen enerjiden düşülmüş olur (BESS yokken üretimle aynıdır).
    Öğrenci başına göstergeler `ogrenci` sayısına bölünerek verilir."""
    ef_oz = EMISYON_BIRLESIK_MARJ if ef_oz is None else ef_oz
    ef_veris = EMISYON_BIRLESIK_MARJ if ef_veris is None else ef_veris
    ef_kapsam2 = EMISYON_KAPSAM2 if ef_kapsam2 is None else ef_kapsam2
    oran = res["oran"]
    modul_lce = LCE_MODUL_FULL_T * oran
    sehpa_kg = SEHPA_KG_FULL * oran
    sehpa_lce = LCE_SEHPA_FULL_T * oran
    inv_lce = res["inv_toplam_kw"] * inv_lce_kg_per_kw / 1000.0
    bess_lce = bess_kwh * BESS_LCE_T_PER_KWH
    toplam_lce = modul_lce + sehpa_lce + inv_lce + bess_lce
    A = res["yillik"]
    yillik_kapsam2 = [q * ef_kapsam2 / 1000.0 for q in A["esolar"]]
    yillik_oz = [q * ef_oz / 1000.0 for q in A["esolar"]]
    yillik_veris = [q * ef_veris / 1000.0 for q in A["egrid"]]
    yillik = [a + b for a, b in zip(yillik_oz, yillik_veris)]
    brut = float(sum(yillik))
    kapsam2 = float(sum(yillik_kapsam2))
    oz_onl = float(sum(yillik_oz))
    veris = float(sum(yillik_veris))
    net = brut - toplam_lce
    n_yil = len(yillik)
    ogr = max(1, int(ogrenci))
    e_oz, e_veris = float(sum(A["esolar"])), float(sum(A["egrid"]))
    return {"modul_lce": modul_lce, "sehpa_kg": sehpa_kg, "sehpa_lce": sehpa_lce, "inv_lce": inv_lce,
            "bess_lce": bess_lce, "toplam_lce": toplam_lce, "yillik_onlenen": yillik,
            "yillik_kapsam2": yillik_kapsam2, "yillik_oz_onlenen": yillik_oz, "yillik_veris": yillik_veris,
            "brut_onlenen": brut, "net_onlenen": net,
            "kapsam2_azaltim": kapsam2, "oz_onlenen": oz_onl, "veris_onlenen": veris,
            "ef_oz": ef_oz, "ef_veris": ef_veris, "ef_kapsam2": ef_kapsam2,
            "oz_enerji_pay": e_oz / (e_oz + e_veris) if (e_oz + e_veris) > 0 else 0.0,  # öz tüketimin teslim edilen enerjideki payı
            "veris_pay": veris / brut if brut > 0 else 0.0,                              # verişin kaçınılan emisyondaki payı
            "cpbt": toplam_lce / yillik[0] if yillik[0] > 0 else 0.0,
            "ogrenci": ogr,
            "ogr_kg_yil_brut_y1": yillik[0] * 1000.0 / ogr,            # 1. yıl brüt kaçınılan, kgCO2/öğrenci·yıl
            "ogr_kg_yil_kapsam2_y1": yillik_kapsam2[0] * 1000.0 / ogr,  # 1. yıl Kapsam 2 azaltımı, kgCO2-eşd./öğrenci·yıl
            "ogr_kg_yil_net_ort": net / n_yil * 1000.0 / ogr,          # 25 yıllık ortalama net, kgCO2/öğrenci·yıl
            "ogr_t_25_net": net / ogr,                                 # 25 yıllık net, tCO2/öğrenci
            "ogr_t_25_kapsam2": kapsam2 / ogr}                         # 25 yıllık Kapsam 2, tCO2-eşd./öğrenci


# --- HARİTA ALTLIKLARI (KDS kampüs haritası) ---
ESRI_UYDU_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
ESRI_YOL_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}"
ESRI_YER_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"
ESRI_UYDU_ATIF = "Esri World Imagery (Esri, Maxar, Earthstar Geographics ve GIS kullanıcı topluluğu)."
HARITA_ATIF = {
    "Uydu görüntüsü": ESRI_UYDU_ATIF,
    "Uydu + yollar ve yer adları": ESRI_UYDU_ATIF[:-1] + "; yol ve yer adı katmanları: Esri.",
    "Koyu harita (CARTO)": "© OpenStreetMap katkıcıları, © CARTO.",
}

# Birbirine yakın binalarda etiket çakışmasını önlemek için etiket konumu: (piksel ofseti, yatay çapa, dikey taban).
# Belirtilmeyen binaların etiketi noktanın üstünde ortalanır.
ETIKET_YERLESIMI = {
    "Kütüphane": ([-13, 0], "end", "center"),
    "Mühendislik Fakültesi": ([13, 0], "start", "center"),
    "İktisadi ve İdari Bilimler Fakültesi": ([0, 14], "middle", "top"),
    "Spor Salonu": ([-13, 0], "end", "center"),
    "Fen ve Spor Bilimleri Fakültesi": ([0, 14], "middle", "top"),
    "Yaşam Merkezi": ([-13, 0], "end", "center"),
    "Sağlık Bilimleri Fakültesi": ([-13, 0], "end", "center"),
}


def harita_stili(secim):
    """pydeck/Streamlit için MapLibre altlık stili. Uydu seçeneklerinde raster kaynaklı stil JSON'u data: URL'si
    olarak döner; CARTO seçeneğinde CARTO Dark Matter stil adresi döner."""
    import json
    import urllib.parse
    if secim == "Koyu harita (CARTO)":
        return "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"
    kaynaklar = {"uydu": {"type": "raster", "tiles": [ESRI_UYDU_URL], "tileSize": 256, "maxzoom": 19,
                          "attribution": "Esri, Maxar, Earthstar Geographics"}}
    katmanlar = [{"id": "uydu", "type": "raster", "source": "uydu"}]
    if secim == "Uydu + yollar ve yer adları":
        for ad, url in (("yol", ESRI_YOL_URL), ("yer", ESRI_YER_URL)):
            kaynaklar[ad] = {"type": "raster", "tiles": [url], "tileSize": 256, "maxzoom": 19}
            katmanlar.append({"id": ad, "type": "raster", "source": ad})
    stil = {"version": 8, "sources": kaynaklar, "layers": katmanlar}
    return "data:application/json;charset=utf-8," + urllib.parse.quote(json.dumps(stil))


# ==============================================================================
# ARAYÜZ
# ==============================================================================
UYGUN_KWP = [tum_binalar[b]["kwp"] for b in UYGUN_BINALAR]
UYGUN_PANEL = [tum_binalar[b]["panel"] for b in UYGUN_BINALAR]


@st.cache_data(show_spinner="Bina koalisyonları hesaplanıyor (2.047 alt küme)...")
def koalisyon_onbellek(iskonto, vergi_orani, amortisman_yontemi, is_modeli, inv_yenileme_modu, ppa_fiyati,
                       yuk_profili="sentetik", emax=None):
    return koalisyon_degerleri(UYGUN_KWP, UYGUN_PANEL, iskonto=iskonto, vergi_orani=vergi_orani,
                               amortisman_yontemi=amortisman_yontemi, is_modeli=is_modeli,
                               inv_yenileme_modu=inv_yenileme_modu, ppa_fiyati=ppa_fiyati, bess_kwh=0.0,
                               yuk_profili=yuk_profili, emax=emax)


@st.cache_data(show_spinner=False)
def shapley_onbellek(iskonto, vergi_orani, amortisman_yontemi, is_modeli, inv_yenileme_modu, ppa_fiyati,
                     yuk_profili="sentetik", emax=None):
    koal = koalisyon_onbellek(iskonto, vergi_orani, amortisman_yontemi, is_modeli, inv_yenileme_modu, ppa_fiyati,
                              yuk_profili, emax)
    return shapley_hesapla(UYGUN_BINALAR, UYGUN_KWP, UYGUN_PANEL, koal=koal)


@st.cache_data(show_spinner="Monte Carlo simülasyonu çalışıyor...")
def mc_onbellek(taban_kw_ogeler, n, seed, dagilim_ogeler):
    return monte_carlo(dict(taban_kw_ogeler), n=n, seed=seed, **dict(dagilim_ogeler))


@st.cache_data(show_spinner=False)
def tornado_onbellek(taban_kw_ogeler, ppa_dahil):
    return tornado_analizi(dict(taban_kw_ogeler), ppa_dahil=ppa_dahil)


@st.cache_data(show_spinner=False)
def esikler_onbellek(taban_kw_ogeler):
    taban_kw = dict(taban_kw_ogeler)
    return {
        "capex": nbd_esigi("capex_carpan", 0.05, 20.0, taban_kw),
        "satis": nbd_esigi("satis_tarifesi", 0.0, 1.0, taban_kw),
        "verim": nbd_esigi("verim_carpan", 0.02, 3.0, taban_kw),
        "oztuk": nbd_esigi("oztuk_tarifesi", 0.0, 1.0, taban_kw),
        "ppa": nbd_esigi("ppa_fiyati", 0.0, 1.0, taban_kw) if taban_kw.get("is_modeli") == "esco" else (None, 0.0, 0.0),
    }


def fmt_iko(x):
    return f"%{x * 100:.2f}" if x is not None else "< %0"


def fmt_gos(x, basamak=1):
    return f"{x:.{basamak}f} yıl" if x is not None else "> 25 yıl"


def tablo_html(df):
    return df.to_html(index=False, escape=False, classes="table table-striped table-dark")


def para(x, ondalik=0):
    """Tutarı € olarak; TL gösterimi açıksa yanında TL karşılığıyla biçimlendirir (hesaplamalar € bazındadır)."""
    metin = f"{x:,.{ondalik}f} €"
    if PARA_TL:
        tl = x * EUR_TL
        metin += f" (≈ {tl / 1e6:,.2f} M TL)" if abs(tl) >= 1e6 else f" (≈ {tl:,.0f} TL)"
    return metin


def excel_dosyasi(sayfalar):
    """{sayfa adı: DataFrame} sözlüğünden .xlsx baytları; openpyxl yoksa None."""
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        return None
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as yazici:
        for ad, df in sayfalar.items():
            df.to_excel(yazici, sheet_name=ad[:31], index=False)
    return tampon.getvalue()


def csv_baytlari(df):
    return df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")


if "secili_binalar" not in st.session_state:
    st.session_state.secili_binalar = list(VARSAYILAN_BINALAR)


def sifirla():
    st.session_state.secili_binalar = []


def tam_kampus_sec():
    st.session_state.secili_binalar = list(VARSAYILAN_BINALAR)


# ==============================================================================
# SOL PANEL
# ==============================================================================
st.sidebar.header("Karar Destek Kontrol Paneli")

gorunum = st.sidebar.radio(
    "Görüntülenecek Sayfa:",
    (
        "Ana Karar Destek Ekranı",
        "Mühendislik Ekonomisi",
        "Risk ve Duyarlılık Analizi",
        "Bütçe Kısıtlı Aşamalandırma",
        "Model Doğrulama (PVsyst VC2 Mutabakatı)",
        "PVsyst: Sistem Özeti",
        "PVsyst: Finansal Rapor",
        "PVsyst: Karbon Bilançosu"
    )
)
st.sidebar.markdown("---")

secilen_binalar = st.sidebar.multiselect(
    "Simülasyona Dahil Edilecek Binalar:",
    options=list(tum_binalar.keys()),
    key="secili_binalar"
)
col_btn1, col_btn2 = st.sidebar.columns(2)
col_btn1.button("Tam Kampüs", on_click=tam_kampus_sec, type="primary", **GENIS)
col_btn2.button("Sıfırla", on_click=sifirla, **GENIS)

st.sidebar.markdown("---")
st.sidebar.subheader("İş Modeli ve Ekonomik Parametreler")

is_modeli_secim = st.sidebar.radio(
    "Yatırım ve İşletme Modeli:",
    list(IS_MODELI_ADLARI.values()),
    help=("Kamu: ETÜ öz kaynağı, kurumlar vergisi yok (PVsyst VC2 baz). "
          "Ticari: öz tüketim tasarrufu gider azaltımı yoluyla vergi matrahını artırır. "
          "ESCO/PPA: yatırımcı santrali kurar, öz tüketilen enerjiyi ikili anlaşma fiyatıyla üniversiteye satar.")
)
is_modeli = [k for k, v in IS_MODELI_ADLARI.items() if v == is_modeli_secim][0]

iskonto_yuzde = st.sidebar.slider(
    "Sermaye Maliyeti / İskonto Oranı, vergi öncesi (%)",
    min_value=3.0, max_value=15.0, value=7.5, step=0.5,
    help="EUR cinsinden nominal oran. Varsayılan %7,50 (PVsyst VC2)."
)
iskonto_orani = iskonto_yuzde / 100.0

if is_modeli == "kamu":
    vergi_yuzde = 0
    st.sidebar.caption("Kamu modelinde kurumlar vergisi uygulanmaz; sermaye maliyeti = %{:.2f}. Gerçekçi modda CAPEX, "
                       "OPEX, BESS ve yenilemeler %{:.0f} KDV dâhildir (kamu KDV'yi indiremez; 0,1200 €/kWh öz tüketim "
                       "değeri de KDV dâhildir).".format(iskonto_yuzde, KDV_ORANI * 100))
else:
    vergi_yuzde = st.sidebar.slider(
        "Kurumlar Vergisi Oranı (%)", min_value=5, max_value=40, value=25, step=5,
        help="Varsayılan %25 (KVK Md. 32 genel oran)."
    )
vergi_orani = vergi_yuzde / 100.0
iskonto_eff = iskonto_orani  # %100 öz kaynak (borçsuz): vergi sonrası akışlar da öz kaynak maliyetiyle indirgenir
if vergi_orani > 0:
    st.sidebar.caption(
        f"Proje %100 öz kaynakla (borçsuz) finanse edildiğinden faiz vergi kalkanı yoktur; vergi sonrası nakit akışları "
        f"da öz kaynak sermaye maliyetiyle (**%{iskonto_yuzde:.2f}**) indirgenir ve vergi sonrası İKO bu orana göre "
        f"değerlendirilir. KDV indirilebildiği için maliyetler ve öz tüketim değeri (0,1000 €/kWh) KDV hariçtir."
    )

ppa_fiyati = st.sidebar.slider(
    "ESCO / PPA ikili anlaşma fiyatı (€/kWh)",
    min_value=0.050, max_value=0.120, value=PPA_VARSAYILAN, step=0.005, format="%.3f",
    help="ESCO modelinde ve İş Modelleri karşılaştırmasında kullanılır; yıllık enflasyon kadar artar. "
         "Perakende birim maliyet (0,120 €/kWh) ile fark üniversitenin net tasarrufudur."
)

amort_secim = st.sidebar.selectbox(
    "Amortisman Yöntemi (10 yıl):",
    ("Doğrusal (DA)", "Karma (Azalan Bakiyeler → DA)", "YTAA"),
    help="Vergili modellerde matrahtan düşülen amortisman yöntemi. Kamu modelinde nakit akışını etkilemez."
)
amort_kod = "Doğrusal (DA)" if amort_secim.startswith("Doğrusal") else ("YTAA" if amort_secim == "YTAA" else "Karma")

inv_mod_secim = st.sidebar.radio(
    "İnvertör Yenileme Modeli:",
    (
        "Gerçekçi yenileme (12. yıl ekipman + kurulum) — baz",
        "PVsyst VC2 mutabakat modu"
    ),
    help="Baz senaryo: 12. yılda invertör ekipman ve kurulum bedeli yeniden yatırım olarak harcanır (vergili modellerde "
         "aktifleştirilip 10 yıl amorti edilir); 25. yılda yenileme yapılmaz. Mutabakat modu, PVsyst VC2 raporundaki "
         "girdileri birebir uygular: 12. ve 25. yılda ekipman/12 tutarında işletme gideri ve VC2'nin alım süresi sonrası "
         "satış bedeli düşüşü (%37; ampirik baz %45 yalnızca gerçekçi modda kullanılır)."
)
inv_mod_kod = "gercek" if inv_mod_secim.startswith("Gerçekçi") else "pvsyst"

st.sidebar.markdown("**Batarya Depolama (BESS)**")
bess_kapasite = st.sidebar.slider(
    "BESS Kapasitesi (kWh, kullanılabilir)", min_value=0, max_value=3000, value=0, step=250,
    help="Kullanılabilir (usable) kapasite; ayrıca DoD uygulanmaz. 0 kWh: bataryasız PVsyst VC2 yapılandırması."
)
bess_birim_cost = st.sidebar.slider(
    "BESS Birim Maliyeti (€/kWh kullanılabilir)", min_value=100, max_value=800, value=int(BESS_BIRIM_FIYAT), step=10,
    disabled=(bess_kapasite == 0),
    help=(f"Kurulu LFP sistemi, kullanılabilir kWh başına. Varsayılan {BESS_BIRIM_FIYAT:.0f} €/kWh: NREL ATB 2025 ve "
          f"Fraunhofer ISE 2024 ticari ölçek maliyetleri (Paket 3). Teknik varsayımlar: RTE %{BESS_RTE * 100:.0f}, "
          f"{BESS_YILLIK_CEVRIM:.0f} çevrim/yıl, yıllık O&M = CAPEX × %{BESS_OPEX_ORANI * 100:.1f}, "
          f"{BESS_YENILEME_YILI}. yılda ilk CAPEX × %{BESS_YENILEME_ORANI * 100:.0f} yenileme.")
)
if bess_kapasite == 0:
    st.sidebar.caption("Birim maliyeti değiştirmek için önce BESS kapasitesi seçin.")

st.sidebar.markdown("---")
st.sidebar.subheader("Gösterim")
para_secim = st.sidebar.radio("Para birimi gösterimi:", ("€", "€ ve TL karşılığı"), horizontal=True)
PARA_TL = para_secim != "€"
EUR_TL = st.sidebar.slider(
    "EUR/TL kuru", min_value=30.0, max_value=90.0, value=EUR_TL_GOSTERIM, step=0.01, format="%.2f", disabled=not PARA_TL,
    help="Yalnızca gösterim içindir; tüm hesaplamalar € bazındadır. Varsayılan 55,13 TL/€: TCMB EVDS Aralık 2026 "
         "ortalaması (55,1252); 0,1200 ve 0,0472 €/kWh tarife bazlarıyla ±%0,2 içinde tutarlıdır."
)

with st.sidebar.expander("Risk analizi ayarları (Monte Carlo)"):
    mc_n = st.slider("Çekiliş sayısı (N)", 1000, 10000, 5000, 1000)
    mc_seed = int(st.number_input("Rastgele sayı tohumu (seed)", min_value=0, max_value=99999, value=42, step=1))
    mc_capex_min = st.slider("CAPEX alt sınırı (PERT, baz = 1,00)", 0.70, 1.00, 0.90, 0.01)
    mc_capex_max = st.slider("CAPEX üst sınırı (PERT, baz = 1,00)", 1.00, 1.50, 1.15, 0.01)
    mc_sigma_verim = round(st.slider(
        "Özgül verim standart sapması (%)", 1.0, 10.0, round(SIGMA_VERIM_BAZ * 100, 2), 0.01, format="%.2f",
        help=(f"Varsayılan %{SIGMA_VERIM_BAZ * 100:.2f}: PVGIS-SARAH3 (2005–2023, 19 yıl, 8° eğim) yıllar arası iklim "
              f"değişkenliği σ_iklim = %{PVGIS_IKLIM_SIGMA * 100:.2f} ile PVsyst VC2 P50–P90 dört sistem belirsizliğinin "
              f"(modül %1,00, invertör %0,50, kirlenme/uyumsuzluk %1,00, degradasyon %1,00) bileşimi "
              f"σ_sistem = %{PVSYST_SISTEM_SIGMA * 100:.2f}, kareler toplamının karekökü (RSS) ile birleştirilmiştir.")
    ) / 100.0, 6)
    mc_sigma_alis = st.slider(
        "Öz tüketim seviye σ (%)", 0.0, 40.0, MC_VARSAYILAN["sigma_alis"] * 100, 0.5, format="%.1f",
        help="Varsayılan %17: EPDK 2016–2026 kamu OG alış tarifesi (TCMB EVDS kuruyla €), 2022 hariç seviye σ; "
             "2022 dahil stres değeri %23.") / 100.0
    mc_sigma_satis = st.slider(
        "Satış bedeli seviye σ (%)", 0.0, 40.0, MC_VARSAYILAN["sigma_satis"] * 100, 0.5, format="%.1f",
        help="Varsayılan %22: EPDK 2016–2026 net satış bedeli (veriş yönlü dağıtım bedeli düşülmüş), 2022 hariç seviye σ; "
             "2022 dahil stres değeri %32.") / 100.0
    mc_sigma_artis = st.slider("Tarife yıllık artış standart sapması (puan)", 0.0, 4.0, 1.5, 0.1) / 100.0
    mc_rho = st.slider("Öz tüketim ve satış tarifeleri arası korelasyon (ρ)", 0.0, 0.95, MC_VARSAYILAN["rho"], 0.05,
                       help="Varsayılan 0,90: EPDK 2016–2026 alış–satış seviye korelasyonu r = 0,92 (%95 GA 0,70–0,98).")
    mc_sigma_opex = st.slider("OPEX standart sapması (%)", 0.0, 30.0, 10.0, 1.0) / 100.0
MC_DAGILIM = dict(MC_VARSAYILAN, capex_min=mc_capex_min, capex_max=mc_capex_max, sigma_verim=mc_sigma_verim,
                  sigma_alis=mc_sigma_alis, sigma_satis=mc_sigma_satis, sigma_artis=mc_sigma_artis, rho=mc_rho,
                  sigma_opex=mc_sigma_opex)

with st.sidebar.expander("Aşamalandırma ayarları"):
    faz1_butce = st.slider("1. Faz yatırım bütçesi (€)", 300_000, 1_300_000, 600_000, 25_000)

with st.sidebar.expander("Model varsayımları (duyarlılık)"):
    yuk_secim = st.radio(
        "Yük profili", ("Sentetik (PVsyst VC2, 2.073 MWh) — baz", "2025 aylık faturalarla ölçekli (3.900 MWh)"),
        help=("Baz: PVsyst VC2 saatlik sentetik profilinden kalibre edilen yıllık doygunluk eğrisi (mutabakatlı, ihtiyatlı). "
              "Ölçekli: VC2 aylık öz tüketim profili, ETÜ 2025 aylık faturası / sentetik aylık yük oranıyla ölçeklenir; "
              "yük biçiminin aynı kaldığı varsayılır. Saatlik OSOS verisi gelene kadar duyarlılık senaryosudur."))
    yuk_kod = "sentetik" if yuk_secim.startswith("Sentetik") else "fatura2025"
    emax_mwh = st.slider(
        "Doygunluk üst asimptotu E_maks (MWh/yıl)", int(E_MAKS_ARALIK[0] / 1000), int(E_MAKS_ARALIK[1] / 1000),
        int(E_MAX_DAY / 1000), 10,
        help=("Baz 1.420 MWh: sentetik profilin güneşli gündüz saatleri talep tavanı (E_User'ın %68,5'i). κ her değerde tam "
              "kampüs VC2 öz tüketimini (1.260.624 kWh) verecek biçimde yeniden kalibre edilir; yalnız alt kümeler değişir."))
    emax_kod = None if emax_mwh * 1000 == E_MAX_DAY else float(emax_mwh * 1000)
    bess_cevrim_sec = st.slider(
        "BESS yıllık tam eşdeğer çevrim", 150, 365, int(BESS_YILLIK_CEVRIM), 25,
        help=("Baz 300 çevrim/yıl bir üst sınır kabulüdür: Erzurum kış aylarında ve bulutlu/karlı günlerde gündüz fazlası "
              "sınırlıdır. Saatlik OSOS verisiyle doğrulanmalıdır."))

ORTAK = dict(
    inv_yenileme_modu=inv_mod_kod, iskonto=iskonto_orani, vergi_orani=vergi_orani,
    amortisman_yontemi=amort_kod, is_modeli=is_modeli, ppa_fiyati=ppa_fiyati,
    yuk_profili=yuk_kod, emax=emax_kod, bess_cevrim=float(bess_cevrim_sec)
)
ref_vergi_orani = vergi_orani if vergi_orani > 0 else 0.25
ref_vergi_yuzde = int(round(ref_vergi_orani * 100))

# --- SEÇİLİ BİNA HESAPLARI ---
gecerli_kapasite = 0.0
toplam_panel = 0
gecerli_bina_isimleri = []
reddedilen_binalar = []
for bina in secilen_binalar:
    if tum_binalar[bina]["uygun"] == "Hayır":
        reddedilen_binalar.append((bina, tum_binalar[bina]["not"]))
    else:
        gecerli_kapasite += tum_binalar[bina]["kwp"]
        toplam_panel += tum_binalar[bina]["panel"]
        gecerli_bina_isimleri.append(bina)

if gecerli_kapasite > 0:
    res = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kwh=bess_kapasite,
                             bess_birim_fiyat=bess_birim_cost, **ORTAK)
    oran = res["oran"]
    inv_sayisi = res["inv_sayisi"]
else:
    res = None
    oran = 0.0
    inv_sayisi = 0

TABAN_KW = dict(kwp=gecerli_kapasite, panels=toplam_panel, bess_kwh=float(bess_kapasite),
                bess_birim_fiyat=float(bess_birim_cost), **ORTAK)
TABAN_OGELER = tuple(sorted(TABAN_KW.items()))
KOAL_ANAHTAR = (iskonto_orani, vergi_orani, amort_kod, is_modeli, inv_mod_kod, ppa_fiyati, yuk_kod, emax_kod)


def aktif_mc():
    return mc_onbellek(TABAN_OGELER, mc_n, mc_seed, tuple(sorted(MC_DAGILIM.items())))


def faz_onerisi(butce, amac="nbd", topsis_c=None, lam=0.7):
    koal = koalisyon_onbellek(*KOAL_ANAHTAR)
    return koal, butce_optimizasyonu(koal, butce, amac=amac, topsis_c=topsis_c, kwp_listesi=UYGUN_KWP, lam=lam)

# ==============================================================================
# ÜST BAŞLIK
# ==============================================================================
col_title, col_logo = st.columns([8, 1])
with col_title:
    st.title("ETÜ Kampüs GES Karar Destek Simülatörü")
with col_logo:
    if os.path.exists("etu_logo.png"):
        st.image("etu_logo.png", **GENIS)


def model_ozeti_satiri():
    vergi_txt = "vergi yok" if vergi_orani == 0 else f"kurumlar vergisi %{vergi_yuzde}, öz kaynak SM"
    kdv_txt = (f"KDV dâhil (%{KDV_ORANI * 100:.0f})" if (is_modeli == "kamu" and inv_mod_kod == "gercek")
               else "KDV hariç")
    inv_txt = "gerçekçi yenileme" if inv_mod_kod == "gercek" else "PVsyst VC2 mutabakat modu"
    yuk_txt = "" if yuk_kod == "sentetik" else " | Yük: 2025 faturalarıyla ölçekli"
    emax_txt = "" if emax_kod is None else f" | E_maks = {emax_mwh:,} MWh"
    return (f"İş modeli: **{IS_MODELI_ADLARI[is_modeli]}** | SM = %{iskonto_yuzde:.2f} ({vergi_txt}) | {kdv_txt} | "
            f"İnvertör: {inv_txt} | BESS: {bess_kapasite:,} kWh{yuk_txt}{emax_txt}")


# ==============================================================================
# 1. ANA KARAR DESTEK EKRANI
# ==============================================================================
if gorunum == "Ana Karar Destek Ekranı":

    if res is not None:
        # --- YÖNETİCİ ÖZETİ ---
        st.markdown("### 🧭 Yönetici Özeti")
        mc = aktif_mc()
        mco = mc_ozet(mc)
        koal_ozet, faz = faz_onerisi(faz1_butce)
        faz_binalar = maske_binalar(faz["maske"], UYGUN_BINALAR) if faz else []
        o1, o2, o3, o4, o5 = st.columns(5)
        o1.metric("NBD (25 yıl)", para(res["nbd"]), f"SM = %{res['iskonto_eff'] * 100:.2f}",
                  delta_color="normal" if res["nbd"] > 0 else "inverse")
        o2.metric("İKO", fmt_iko(res["ivo"]),
                  f"{(res['ivo'] - res['iskonto_eff']) * 100:+.2f} puan (SM'ye göre)" if res["ivo"] is not None else None)
        o3.metric("İskontolu Geri Ödeme", fmt_gos(res["gos_isk"]),
                  f"Basit: {res['gos_basit']:.1f} yıl" if res["gos_basit"] is not None else None, delta_color="off")
        o4.metric("Zarar Olasılığı P(NBD < 0)", f"%{mco['p_zarar'] * 100:.1f}",
                  f"Monte Carlo, N = {mc['n']:,}", delta_color="off")
        if faz:
            o5.metric(f"Önerilen 1. Faz (bütçe {faz1_butce / 1000:,.0f} k€)", f"{len(faz_binalar)} bina, {faz['kwp']:,.0f} kWp",
                      f"CAPEX {faz['capex'] / 1000:,.0f} k€ · NBD {faz['nbd'] / 1000:,.0f} k€", delta_color="off")
        else:
            o5.metric("Önerilen 1. Faz", "Bütçe yetersiz", delta_color="off")
        karar = ("kabul edilebilir" if (res["nbd"] > 0 and res["ivo"] is not None and res["ivo"] >= res["iskonto_eff"])
                 else "mevcut parametrelerle kabul edilemez")
        st.info(
            f"Seçili yapılandırma ({len(gecerli_bina_isimleri)} bina, {gecerli_kapasite:,.0f} kWp, CAPEX {para(res['capex_toplam'])}) "
            f"ekonomik olarak **{karar}**. Belirsizlik altında NBD'nin %80 yüzdelik aralığı (P10–P90) "
            f"**{para(mco['nbd_p10'])} – {para(mco['nbd_p90'])}**, medyanı **{para(mco['nbd_p50'])}**. "
            + (f"{faz1_butce:,.0f} € bütçeyle NBD'yi en büyükleyen 1. faz: {', '.join(faz_binalar)}." if faz else "")
        )

        ozet_df = pd.DataFrame([
            ("İş modeli", IS_MODELI_ADLARI[is_modeli]), ("Seçili bina sayısı", len(gecerli_bina_isimleri)),
            ("Seçili binalar", ", ".join(gecerli_bina_isimleri)), ("Kurulu güç (kWp)", round(gecerli_kapasite, 2)),
            ("İnvertör", res["inv_dagilim"]), ("BESS (kWh)", bess_kapasite),
            ("Sermaye maliyeti, vergi öncesi (%)", iskonto_yuzde), ("Kurumlar vergisi (%)", vergi_yuzde),
            ("Kullanılan sermaye maliyeti (%)", round(res["iskonto_eff"] * 100, 3)),
            ("İnvertör yenileme modeli", inv_mod_secim), ("CAPEX (€)", round(res["capex_toplam"], 2)),
            ("1. yıl OPEX (€)", round(res["opex_y1"], 2)), ("Yıllık üretim (kWh)", round(res["uretim_y1"])),
            ("Öz tüketim (kWh)", round(res["esolar_y1"])), ("Şebekeye satış (kWh)", round(res["egrid_y1"])),
            ("NBD (€)", round(res["nbd"], 2)), ("İKO (%)", round(res["ivo"] * 100, 3) if res["ivo"] is not None else None),
            ("İskontolu geri ödeme (yıl)", round(res["gos_isk"], 2) if res["gos_isk"] is not None else None),
            ("LCOE, vergi hariç (€/kWh)", round(res["lcoe"], 5)),
            ("Monte Carlo N / seed", f"{mc['n']} / {mc['seed']}"), ("P(NBD < 0) (%)", round(mco["p_zarar"] * 100, 2)),
            ("NBD P5 / P10 / P50 / P90 / P95 (€)", " / ".join(f"{mco[f'nbd_p{q}']:,.0f}" for q in (5, 10, 50, 90, 95))),
            ("1. Faz bütçesi (€)", faz1_butce), ("1. Faz binaları", ", ".join(faz_binalar)),
            ("1. Faz CAPEX (€)", round(faz["capex"], 2) if faz else None), ("1. Faz NBD (€)", round(faz["nbd"], 2) if faz else None),
        ], columns=["Gösterge", "Değer"])
        ozet_df["Değer"] = ozet_df["Değer"].astype(str)
        sh_aktar = shapley_onbellek(*KOAL_ANAHTAR)
        bina_df = pd.DataFrame({"Bina": UYGUN_BINALAR, "Güç (kWp)": UYGUN_KWP,
                                "Tekil NBD (€)": np.round(sh_aktar["tekil"], 2),
                                "Son-giren katkı (€)": np.round(sh_aktar["son_giren"], 2),
                                "Shapley değeri (€)": np.round(sh_aktar["shapley"], 2)})
        gos_txt = lambda g: round(g, 2) if g <= PROJE_OMRU else "> 25"
        mc_df = pd.DataFrame({"Gösterge": ["NBD (€)", "İKO (%)", "İskontolu geri ödeme (yıl)"],
                              **{f"P{q}": [round(mco[f"nbd_p{q}"], 2), round(mco[f"iko_p{q}"] * 100, 3), gos_txt(mco[f"gos_p{q}"])]
                                 for q in (5, 10, 50, 90, 95)}})
        d1, d2, d3 = st.columns(3)
        xlsx = excel_dosyasi({"Özet": ozet_df, "Nakit Akışı": res["tablo"], "Bina Katkıları": bina_df,
                              "Monte Carlo": mc_df})
        if xlsx is not None:
            d1.download_button("📥 Senaryo raporu (Excel)", xlsx, file_name="ETU_GES_senaryo.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", **GENIS)
        else:
            d1.caption("Excel dışa aktarımı için ortama `openpyxl` paketi eklenmelidir.")
        d2.download_button("📄 Özet göstergeler (CSV)", csv_baytlari(ozet_df), file_name="ETU_GES_ozet.csv",
                           mime="text/csv", **GENIS)
        d3.download_button("📄 25 yıllık nakit akışı (CSV)", csv_baytlari(res["tablo"]), file_name="ETU_GES_nakit_akisi.csv",
                           mime="text/csv", **GENIS)
        st.divider()

    for bina_adi, sebep in reddedilen_binalar:
        st.error(f"**{bina_adi}** kurulum kapsamı dışındadır: {sebep}")

    if res is not None:
        st.success(
            f"Seçilen **{len(gecerli_bina_isimleri)} bina** ({toplam_panel:,} panel, **{gecerli_kapasite:,.2f} kWp**, "
            f"invertör: {res['inv_dagilim']}, DC/AC = {res['dc_ac']:.2f}) simüle edildi."
        )
        st.caption(model_ozeti_satiri())

        st.markdown("### 📊 Temel Ekonomik ve Teknik Göstergeler")
        st.info(
            f"**Panel:** JinkoSolar JKM-580N-72HL4-V N-tipi (580 Wp) | "
            f"**İnvertör:** {res['inv_dagilim']} | "
            f"**Özgül Yatırım:** {res['ozgul_capex']:.2f} €/Wp | "
            f"**Öz Tüketim Oranı (üretimin):** %{res['oztuketim_orani']:.1f}"
        )

        f1, f2, f3, f4, f5, f6 = st.columns(6)
        f1.metric("Toplam CAPEX", para(res["capex_toplam"]))
        f2.metric("1. Yıl OPEX", para(res["opex_y1"]) + "/yıl")
        f3.metric("LCOE (vergi hariç)", f"{res['lcoe']:.4f} €/kWh")
        sm_etiket = f"SM = %{res['iskonto_eff'] * 100:.2f}"
        if res["nbd"] > 0:
            f4.metric("NBD (25 yıl)", "+" + para(res["nbd"]), sm_etiket)
        else:
            f4.metric("NBD (25 yıl)", para(res["nbd"]), "-" + sm_etiket)
        if res["ivo"] is not None:
            iko_y = res["ivo"] * 100.0
            fark = iko_y - res["iskonto_eff"] * 100.0
            f5.metric("Vergi Sonrası İKO" if vergi_orani > 0 else "İKO", f"%{iko_y:.2f}", f"{fark:+.2f} puan (SM'ye göre)")
        else:
            f5.metric("İKO", "Hesaplanamaz", "-Negatif akış")
        if res["gos_isk"] is not None:
            f6.metric("İskontolu Geri Ödeme", f"{res['gos_isk']:.1f} yıl", f"Basit: {res['gos_basit']:.1f} yıl")
        else:
            f6.metric("İskontolu Geri Ödeme", "> 25 yıl", "-Geri dönmez")

        brut_denge = res["uretim_y1"] / ETU_ORT_TUKETIM * 100.0
        anlik_pay = res["esolar_y1"] / ETU_ORT_TUKETIM * 100.0

        if res["nbd"] > 0 and res["ivo"] is not None and res["ivo"] >= res["iskonto_eff"]:
            st.success(
                f"**Karar Değerlendirmesi:** Seçilen **{len(gecerli_bina_isimleri)} bina ({gecerli_kapasite:,.2f} kWp)** "
                f"yapılandırması, %{res['iskonto_eff'] * 100:.2f} sermaye maliyetinde **+{res['nbd']:,.0f} €** NBD ve "
                f"**%{res['ivo'] * 100:.2f}** İKO ile ekonomik olarak **kabul edilebilir** bölgededir. Yıllık üretim ETÜ'nün "
                f"2023–2025 ortalama tüketiminin brüt **%{brut_denge:.1f}**'ine eşittir; bunun **%{anlik_pay:.1f}**'lik kısmı "
                f"üretim anında kampüste doğrudan tüketilir, kalan üretim şebekeye satılır."
            )
        else:
            st.error(
                f"**Karar Değerlendirmesi:** Seçilen parametrelerde NBD (**{res['nbd']:,.0f} €**) negatiftir veya İKO "
                f"%{res['iskonto_eff'] * 100:.2f} sermaye maliyetinin altındadır. Sabit maliyetlerin daha geniş kapasiteye "
                f"yayılması veya BESS/vergi parametrelerinin gözden geçirilmesi önerilir."
            )

        st.divider()
        st.markdown("### ⚡ ETÜ Elektrik Tüketimi (2023–2025) ve Planlanan GES Üretimi")
        t1, t2, t3, t4 = st.columns(4)
        t1.metric("2023 Tüketimi", f"{ETU_TUKETIM['2023']:,.0f} kWh")
        t2.metric("2024 Tüketimi", f"{ETU_TUKETIM['2024']:,.0f} kWh")
        t3.metric("2025 Tüketimi", f"{ETU_TUKETIM['2025']:,.2f} kWh")
        t4.metric("3 Yıllık Ortalama", f"{ETU_ORT_TUKETIM:,.0f} kWh")

        u1, u2, u3 = st.columns(3)
        u1.metric("Seçili GES Yıllık Üretimi", f"{res['uretim_y1']:,.0f} kWh")
        u2.metric(
            "Brüt Yıllık Üretim / Tüketim Dengesi", f"%{brut_denge:.1f}",
            help="Yıllık toplam GES üretiminin 3 yıllık ortalama tüketime oranı. Üretimin zamanlaması dikkate alınmaz; "
                 "öğle saatlerindeki fazla üretim şebekeye satılırken kış akşamlarındaki tüketim şebekeden karşılanır."
        )
        u3.metric(
            "Doğrudan Güneşten Anlık Karşılama Payı", f"%{anlik_pay:.1f}",
            help="Üretildiği saatte kampüste tüketilen GES enerjisinin (öz tüketim) 3 yıllık ortalama tüketime oranı. "
                 "Öz tüketim, PVsyst VC2 saatlik yük profili (2.073 MWh/yıl) ile hesaplanmıştır; gerçek tüketim bu "
                 "profilden yüksek olduğundan değer ihtiyatlıdır."
        )

        fig_tuk = go.Figure()
        fig_tuk.add_trace(go.Bar(
            x=["2023 Tüketimi", "2024 Tüketimi", "2025 Tüketimi", "3 Yıl Ortalama", "GES Üretimi", "Doğrudan Öz Tüketim"],
            y=[ETU_TUKETIM["2023"] / 1000.0, ETU_TUKETIM["2024"] / 1000.0, ETU_TUKETIM["2025"] / 1000.0,
               ETU_ORT_TUKETIM / 1000.0, res["uretim_y1"] / 1000.0, res["esolar_y1"] / 1000.0],
            marker_color=["#4A90E2", "#4A90E2", "#4A90E2", "#7F8C8D", "#2ECC71", "#F39C12"],
            text=[f"{ETU_TUKETIM['2023'] / 1000:,.0f} MWh", f"{ETU_TUKETIM['2024'] / 1000:,.0f} MWh",
                  f"{ETU_TUKETIM['2025'] / 1000:,.0f} MWh", f"{ETU_ORT_TUKETIM / 1000:,.0f} MWh",
                  f"{res['uretim_y1'] / 1000:,.0f} MWh", f"{res['esolar_y1'] / 1000:,.0f} MWh"],
            textposition="outside"
        ))
        fig_tuk.update_layout(
            title="ETÜ Yıllık Elektrik Tüketimi, GES Üretimi ve Doğrudan Öz Tüketim (MWh/yıl)",
            yaxis_title="Enerji (MWh/yıl)", height=360, margin=dict(t=45, b=10, l=10, r=10)
        )
        st.plotly_chart(fig_tuk, **GENIS)

        df_t = res["tablo"]
        fig_amort = go.Figure()
        fig_amort.add_trace(go.Scatter(
            x=df_t["Yıl"], y=df_t["Birikmiş İskontolu Kâr"], mode="lines+markers",
            name=f"İskontolu kümülatif nakit (SM = %{res['iskonto_eff'] * 100:.2f})",
            line=dict(color="mediumseagreen", width=3)
        ))
        fig_amort.add_trace(go.Scatter(
            x=df_t["Yıl"], y=df_t["Birikmiş Basit Nakit"], mode="lines",
            name="İskontosuz kümülatif nakit", line=dict(color="royalblue", width=2, dash="dot")
        ))
        fig_amort.add_hline(y=0, line_dash="dash", line_color="red", annotation_text="Başabaş (geri ödeme)")
        fig_amort.update_layout(
            title="25 Yıllık Kümülatif Nakit Akışı", xaxis_title="Yıl", yaxis_title="€",
            height=340, margin=dict(t=40, b=0, l=0, r=0)
        )
        st.plotly_chart(fig_amort, **GENIS)

        st.divider()
        st.markdown("### ☀️ ETÜ Kampüs GES Konsept Görseli")
        kampus_plani_yolu = resim_bul("Kampus_Plani_Temiz")
        if kampus_plani_yolu:
            st.image(kampus_plani_yolu, **GENIS)
            st.caption("ETÜ kampüsü genel görünümü ve planlanan GES kurulum noktaları (konsept görsel).")
        else:
            st.info("'Kampus_Plani_Temiz' adlı görsel proje dizinine eklendiğinde burada gösterilecektir.")

        # --- HARİTA ---
        st.markdown("### 🗺️ Kampüs Konumlandırması")
        harita_satirlari = []
        for b_adi, b in tum_binalar.items():
            if b["uygun"] == "Hayır":
                durum, renk = f"Kapsam dışı — {b['not']}", [150, 150, 150, 230]
            elif b_adi in gecerli_bina_isimleri:
                durum, renk = f"Seçili — {b['kwp']:.2f} kWp, {b['panel']} panel", [230, 40, 40, 255]
            else:
                durum, renk = f"Uygun, seçili değil — {b['kwp']:.2f} kWp", [60, 140, 230, 230]
            ofset, capa, taban = ETIKET_YERLESIMI.get(b_adi, ([0, -14], "middle", "bottom"))
            harita_satirlari.append({"Bina_Adi": b_adi, "Bilgi": durum, "Enlem": b["lat"], "Boylam": b["lon"], "Renk": renk,
                                     "Ofset": ofset, "Capa": capa, "Taban": taban})
        binalar_df = pd.DataFrame(harita_satirlari)

        # Altlık harita: Streamlit'in pydeck bileşeni altlığı MapLibre stiliyle çizer. deck.gl TileLayer'ı görüntü
        # karosu çizmediğinden (varsayılan alt katman GeoJSON'dur) uydu görüntüsü raster kaynaklı bir MapLibre stili
        # olarak verilir; stil JSON'u bir data: URL'sine gömülür (harici stil dosyası gerekmez).
        altlik_sec = st.radio(
            "Altlık harita:",
            ["Uydu görüntüsü", "Uydu + yollar ve yer adları", "Koyu harita (CARTO)"],
            horizontal=True, key="altlik_harita",
            help="Uydu altlığı Esri World Imagery karolarıdır; görüntülenmesi için internet bağlantısı gerekir.",
        )
        bina_etiketi = st.checkbox("Bina adlarını haritada göster", value=True, key="harita_etiket")
        map_style_sec = harita_stili(altlik_sec)

        pin_layer = pdk.Layer(
            "ScatterplotLayer", data=binalar_df, get_position="[Boylam, Enlem]",
            get_fill_color="Renk", get_line_color=[255, 255, 255, 255],
            get_radius=18, get_line_width=3, stroked=True, pickable=True, auto_highlight=True
        )
        harita_katmanlari = [pin_layer]
        if bina_etiketi:
            harita_katmanlari.append(pdk.Layer(
                "TextLayer", data=binalar_df, get_position="[Boylam, Enlem]", get_text="Bina_Adi",
                get_size=13, get_color=[255, 255, 255, 255], get_pixel_offset="Ofset",
                get_text_anchor="Capa", get_alignment_baseline="Taban",
                character_set=pdk.types.String("auto"),  # Türkçe karakterler (ş, ğ, İ, ı, ö, ü, ç)
                font_family=pdk.types.String("Arial, Helvetica, sans-serif"), font_weight=700,
                font_settings={"sdf": True}, outline_width=4, outline_color=[0, 0, 0, 255],
            ))
        ipucu = {"html": "<b>{Bina_Adi}</b><br/>{Bilgi}", "style": {"backgroundColor": "#1e1e1e", "color": "white"}}

        map_col1, map_col2 = st.columns(2)
        with map_col1:
            st.markdown("**Kuşbakışı (2B) Görünüm**")
            r_2d = pdk.Deck(layers=harita_katmanlari, map_style=map_style_sec, tooltip=ipucu,
                            initial_view_state=pdk.ViewState(latitude=39.9232, longitude=41.2326, zoom=14.0, pitch=0))
            st.pydeck_chart(r_2d, **GENIS)
        with map_col2:
            st.markdown("**Eğimli (3B) Görünüm**")
            r_3d = pdk.Deck(layers=harita_katmanlari, map_style=map_style_sec, tooltip=ipucu,
                            initial_view_state=pdk.ViewState(latitude=39.9210, longitude=41.2342, zoom=14.45, pitch=55, bearing=-15))
            st.pydeck_chart(r_3d, **GENIS)
        st.caption(
            "Kırmızı: seçili binalar · Mavi: uygun ancak seçili olmayan binalar · Gri: kapsam dışı yapılar "
            "(üzerine gelindiğinde eleme gerekçesi görünür). Altlık: " + HARITA_ATIF[altlik_sec] + " "
            "3B görünümde Ctrl (Mac'te Cmd) + sürükleme ile döndürülebilir."
        )
        st.markdown(tablo_html(pd.DataFrame(
            [{"Kapsam Dışı Yapı": b, "Eleme Gerekçesi": v["not"]} for b, v in tum_binalar.items() if v["uygun"] == "Hayır"]
        )), unsafe_allow_html=True)

        st.divider()
        st.markdown("### 🏢 Seçili Bina Detayları")
        if len(gecerli_bina_isimleri) > 0:
            sekmeler = st.tabs(gecerli_bina_isimleri)
            for i, bina_adi in enumerate(gecerli_bina_isimleri):
                with sekmeler[i]:
                    tab_col1, tab_col2 = st.columns([1, 3])
                    bina_bilgi = tum_binalar[bina_adi]
                    with tab_col1:
                        st.markdown(f"**📍 Bina:** {bina_adi}")
                        st.markdown(f"**⚡ Kapasite:** {bina_bilgi['kwp']:.2f} kWp")
                        st.markdown(f"**📏 Panel Sayısı:** {bina_bilgi['panel']} adet")
                        st.markdown(f"**☀️ Yıllık Tahmini Üretim:** {bina_bilgi['kwp'] * OZGUL_VERIM:,.0f} kWh "
                                    f"(kampüs ortalama özgül verimi {OZGUL_VERIM:,.0f} kWh/kWp)")
                        st.markdown(f"**📝 Not:** {bina_bilgi['not']}")
                    with tab_col2:
                        img_col1, img_col2 = st.columns(2)
                        temiz_isim = bina_adi.replace(" ", "_")
                        render_yolu = resim_bul(temiz_isim)
                        pvsyst_yolu = resim_bul(f"{temiz_isim}_pvsyst")
                        with img_col1:
                            if render_yolu:
                                st.image(render_yolu, caption=f"{bina_adi} — Mimari Görünüm", **GENIS)
                            else:
                                st.caption(f"Mimari görsel bekleniyor (`{temiz_isim}.png`)")
                        with img_col2:
                            if pvsyst_yolu:
                                st.image(pvsyst_yolu, caption=f"{bina_adi} — PVsyst Yerleşim Planı", **GENIS)
                            else:
                                st.caption(f"PVsyst yerleşim planı bekleniyor (`{temiz_isim}_pvsyst.png`)")

        st.divider()
        st.markdown("### 📋 ETÜ Kampüs Binaları Envanteri")
        df_env = pd.DataFrame(tum_binalar).T.reset_index().rename(
            columns={"index": "Bina Adı", "uygun": "Kurulum", "kwp": "Kapasite (kWp)", "panel": "Panel",
                     "lat": "Enlem", "lon": "Boylam", "not": "Açıklama"}
        )
        df_env["Kapasite (kWp)"] = df_env["Kapasite (kWp)"].apply(lambda x: f"{float(x):.2f}")
        df_env["Enlem"] = df_env["Enlem"].apply(lambda x: f"{float(x):.5f}")
        df_env["Boylam"] = df_env["Boylam"].apply(lambda x: f"{float(x):.5f}")
        st.markdown(tablo_html(df_env), unsafe_allow_html=True)

    else:
        st.info("Lütfen sol menüden en az bir uygun bina seçin.")

# ==============================================================================
# 2. MÜHENDİSLİK EKONOMİSİ
# ==============================================================================
elif gorunum == "Mühendislik Ekonomisi":
    st.header("Mühendislik Ekonomisi Analizleri")

    if res is None:
        st.warning("Lütfen sol menüden en az bir uygun bina seçin.")
    else:
        st.success(f"Aktif değerlendirme: {len(gecerli_bina_isimleri)} bina ({gecerli_kapasite:,.2f} kWp) | {model_ozeti_satiri()}")

        me_tab1, me_tab2, me_tab3, me_tab4, me_tab5, me_tab6 = st.tabs([
            "Bugünkü, Eşdeğer Yıllık ve Gelecek Değer",
            "İKO ve Artımlı İKO",
            "Geri Ödeme, Başabaş ve Maliyet Eşitleme",
            "Amortisman ve Vergi Sonrası İKO",
            "İş Modelleri: Kamu / Ticari / ESCO",
            "İnvertör Yenileme Analizi"
        ])

        # --- BUGÜNKÜ DEĞER, EŞDEĞER YILLIK DEĞER, GELECEK DEĞER ---
        with me_tab1:
            st.markdown("### 📐 Bugünkü Değer, Eşdeğer Yıllık Değer ve Gelecek Değer")
            st.markdown(
                f"25 yıllık nakit akışları paranın zaman değeri ilkesiyle bugüne (NBD), eşdeğer yıllık tutarlara (EDYK) ve "
                f"proje sonuna (NGD) indirgenmiştir. Kullanılan sermaye maliyeti: **%{res['iskonto_eff'] * 100:.3f}**."
            )
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Gelirlerin Bugünkü Değeri", f"{res['gsd']:,.0f} €")
            m2.metric("Maliyetlerin Bugünkü Değeri", f"{res['msd']:,.0f} €")
            m3.metric("NBD", f"{res['nbd']:,.0f} €", "Kabul" if res["nbd"] > 0 else "-Red")
            m4.metric("NGD (25. yıl)", f"{res['ngd']:,.0f} €")
            y1, y2, y3, y4 = st.columns(4)
            y1.metric("EDYG (Eşdeğer Yıllık Gelir)", f"{res['edyg']:,.0f} €/yıl")
            y2.metric("EDYM (Eşdeğer Yıllık Maliyet)", f"{res['edym']:,.0f} €/yıl")
            y3.metric("EDYK = EDYG − EDYM", f"{res['edyk']:,.0f} €/yıl")
            y4.metric("LCOE (vergi hariç)", f"{res['lcoe']:.4f} €/kWh")
            st.caption(
                "LCOE = [CAPEX + BD(OPEX + yeniden yatırım)] / BD(üretim), vergi öncesi sermaye maliyetiyle (i) iskontolanır. "
                "Maliyetlerin Bugünkü Değeri, vergili modellerde kurumlar vergisini de içerir."
            )

            if res["nbd"] > 0:
                st.info(
                    f"**Değerlendirme:** Gelirlerin bugünkü değeri (**{res['gsd']:,.0f} €**), maliyetlerin bugünkü değerini "
                    f"(**{res['msd']:,.0f} €**) aşarak **+{res['nbd']:,.0f} €** NBD üretmektedir. Eşdeğer yıllık bazda proje "
                    f"her yıl **{res['edyk']:,.0f} €** net kazanç sağlar; birim üretim maliyeti (**{res['lcoe']:.4f} €/kWh**), "
                    f"kamu perakende birim maliyetinin ({TARIFE_OZTUK_Y1:.4f} €/kWh) altındadır. NBD > 0, EDYK > 0 ve NGD > 0 "
                    f"ölçütleri yatırımın kabulünü desteklemektedir."
                )
            else:
                st.warning(
                    f"**Değerlendirme:** Maliyetlerin bugünkü değeri (**{res['msd']:,.0f} €**) gelirlerin bugünkü değerini "
                    f"(**{res['gsd']:,.0f} €**) aşmaktadır (NBD = **{res['nbd']:,.0f} €**, EDYK = **{res['edyk']:,.0f} €/yıl**)."
                )

            st.markdown("#### NBD – İskonto Oranı Duyarlılık Eğrisi")
            oranlar = np.linspace(0.0, 0.25, 51)
            nsd_egrisi = [sum(cf / ((1.0 + r) ** t) for t, cf in enumerate(res["nakit_akislari"])) for r in oranlar]
            fig_duy = go.Figure()
            fig_duy.add_trace(go.Scatter(x=oranlar * 100.0, y=nsd_egrisi, mode="lines", name="NBD(i)",
                                         line=dict(color="#1F77B4", width=3)))
            fig_duy.add_hline(y=0, line_dash="dash", line_color="red")
            fig_duy.add_vline(x=res["iskonto_eff"] * 100.0, line_dash="dot", line_color="orange",
                              annotation_text=f"SM (%{res['iskonto_eff'] * 100:.2f})")
            if res["ivo"] is not None and 0 <= res["ivo"] <= 0.25:
                fig_duy.add_trace(go.Scatter(x=[res["ivo"] * 100.0], y=[0], mode="markers+text",
                                             marker=dict(color="green", size=12), text=[f"İKO = %{res['ivo'] * 100:.2f}"],
                                             textposition="top right", name="İKO"))
            fig_duy.update_layout(xaxis_title="İskonto oranı (%)", yaxis_title="NBD (€)", height=360,
                                  margin=dict(t=30, b=10, l=10, r=10))
            st.plotly_chart(fig_duy, **GENIS)

            # --- BİNA BAZLI KATKI: TEKİL, SON-GİREN, SHAPLEY ---
            st.markdown("#### 🏢 Bina Bazlı Değer Katkısı: Tekil Kurulum, Marjinal Katkı ve Shapley Değeri")
            sh = shapley_onbellek(*KOAL_ANAHTAR)
            satirlar = []
            for i, b_adi in enumerate(UYGUN_BINALAR):
                b = tum_binalar[b_adi]
                rb = simulasyon_hesapla(b["kwp"], b["panel"], bess_kwh=0.0, **ORTAK)
                satirlar.append({
                    "Bina": b_adi,
                    "Güç (kWp)": f"{b['kwp']:.2f}",
                    "Tekil: İnvertör": rb["inv_dagilim"],
                    "Tekil: Özgül CAPEX (€/Wp)": f"{rb['ozgul_capex']:.2f}",
                    "Tekil: Öz Tüketim (%)": f"%{rb['oztuketim_orani']:.1f}",
                    "Tekil: NBD (€)": f"{sh['tekil'][i]:,.0f}",
                    "Tekil: İKO": fmt_iko(rb["ivo"]),
                    "Marjinal Katkı, Son-Giren (€)": f"{sh['son_giren'][i]:,.0f}",
                    "Shapley Değeri (€)": f"{sh['shapley'][i]:,.0f}",
                    "Shapley Payı (%)": f"%{sh['shapley'][i] / sh['v_tam'] * 100:.1f}" if sh["v_tam"] != 0 else "—",
                })
            satirlar.append({
                "Bina": "TOPLAM", "Güç (kWp)": f"{sum(tum_binalar[b]['kwp'] for b in UYGUN_BINALAR):.2f}",
                "Tekil: İnvertör": "", "Tekil: Özgül CAPEX (€/Wp)": "", "Tekil: Öz Tüketim (%)": "",
                "Tekil: NBD (€)": f"{sum(sh['tekil']):,.0f}", "Tekil: İKO": "",
                "Marjinal Katkı, Son-Giren (€)": f"{sum(sh['son_giren']):,.0f}",
                "Shapley Değeri (€)": f"{sum(sh['shapley']):,.0f}", "Shapley Payı (%)": "%100,0",
            })
            st.markdown(tablo_html(pd.DataFrame(satirlar)), unsafe_allow_html=True)
            fark_sh = sum(sh["shapley"]) - sh["v_tam"]
            st.caption(
                f"Bütünleşik 11 bina NBD'si v(N) = **{sh['v_tam']:,.0f} €**; Shapley değerleri toplamı = "
                f"**{sum(sh['shapley']):,.0f} €** (fark {fark_sh:,.2f} €). Tekil kurulum NBD'leri toplanamaz: her bina tek başına "
                f"değerlendirildiğinde kampüs yükünün tamamını kendi üretimiyle karşılıyormuş gibi yüksek öz tüketim oranı alır ve "
                f"aynı yük birden fazla kez sayılır. Son-giren katkısı, binanın bütünleşik projeye en son eklenmesinin NBD'ye "
                f"etkisidir. Shapley değeri ise binanın 2.047 olası bina koalisyonundaki ortalama marjinal katkısıdır ve "
                f"bütünleşik NBD'yi binalar arasında eksiksiz paylaştırır. Hesaplama BESS'siz ve sol paneldeki iş modeli, "
                f"sermaye maliyeti ve invertör yenileme varsayımlarıyla yapılır."
            )

        # --- İKO VE ARTIMLI İKO ---
        with me_tab2:
            st.markdown("### 📈 İç Kârlılık Oranı (İKO) ve Artımlı İKO (ΔİKO)")
            st.markdown(
                "Farklı ilk yatırım tutarlarına sahip alternatifler yalnızca tekil İKO ile sıralandığında NBD ölçütüyle çelişki "
                "doğabilir. Ek yatırımın verimliliği, fark nakit akışlarından hesaplanan **Artımlı İKO (ΔİKO)** ile sermaye "
                "maliyeti karşılaştırılarak değerlendirilir (ΔİKO ≥ SM ise büyük yatırım seçilir)."
            )
            if bess_kapasite > 0:
                alt_kucuk_ad = f"A: Bataryasız ({gecerli_kapasite:,.0f} kWp)"
                alt_buyuk_ad = f"B: Bataryalı (+{bess_kapasite:,} kWh BESS)"
                alt_a = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kwh=0.0, **ORTAK)
                alt_b = res
            elif oran < 0.999:
                alt_kucuk_ad = f"A: Seçili kısmi sistem ({gecerli_kapasite:,.0f} kWp)"
                alt_buyuk_ad = f"B: Tam kampüs ({CAP_FULL:,.0f} kWp)"
                alt_a = res
                alt_b = simulasyon_hesapla(CAP_FULL, PANEL_FULL, bess_kwh=0.0, **ORTAK)
            else:
                faz1 = ["Mühendislik Fakültesi", "Garaj", "İktisadi ve İdari Bilimler Fakültesi"]
                faz1_kwp = sum(tum_binalar[b]["kwp"] for b in faz1)
                faz1_pan = sum(tum_binalar[b]["panel"] for b in faz1)
                alt_kucuk_ad = f"A: En büyük üç bina ({faz1_kwp:,.0f} kWp)"
                alt_buyuk_ad = f"B: Tam kampüs, 11 bina ({CAP_FULL:,.0f} kWp)"
                alt_a = simulasyon_hesapla(faz1_kwp, faz1_pan, bess_kwh=0.0, **ORTAK)
                alt_b = res

            fark_na = [b - a for a, b in zip(alt_a["nakit_akislari"], alt_b["nakit_akislari"])]
            delta_iko = iko_hesapla(fark_na)
            delta_nbd = alt_b["nbd"] - alt_a["nbd"]
            ek_yatirim = alt_b["capex_toplam"] - alt_a["capex_toplam"]
            sm = res["iskonto_eff"]

            k1, k2, k3 = st.columns(3)
            k1.metric("Ek Yatırım (B − A)", f"{ek_yatirim:,.0f} €")
            k2.metric("Artımlı NBD (ΔNBD)", f"{delta_nbd:+,.0f} €")
            k3.metric("Artımlı İKO (ΔİKO)", fmt_iko(delta_iko), f"SM: %{sm * 100:.2f}")
            if bess_kapasite > 0:
                bk = bess_aylik_cevrim_kontrolu(float(bess_kapasite), kwp=gecerli_kapasite, yuk_profili=yuk_kod)
                with st.expander(f"BESS çevrim kabulünün aylık kontrolü (üst sınır ≈ {bk['yillik_ust_sinir']:,.0f} çevrim/yıl)"):
                    st.markdown(
                        f"Model {bess_cevrim_sec} tam eşdeğer çevrim/yıl kullanır. Aylık ortalama günlük gündüz fazlası ve gece "
                        f"talebiyle sınırlanan çevrim sayısı yıllık **≈ {bk['yillik_ust_sinir']:,.0f}** çıkar; bulutlu/karlı günler "
                        f"ve gün içi değişkenlik modellenmediğinden gerçek değer bunun da altındadır. Bu nedenle BESS sonuçları "
                        f"bataryanın faydasını üstten tahmin eder.")
                    dfb = bk["tablo"].copy()
                    for c in ("Günlük fazla (kWh)", "Günlük gece talebi (kWh)", "Aylık çevrim (üst sınır)"):
                        dfb[c] = dfb[c].map(lambda v: f"{v:,.0f}")
                    dfb["Çevrim/gün (üst sınır)"] = dfb["Çevrim/gün (üst sınır)"].map(lambda v: f"{v:.2f}")
                    st.markdown(tablo_html(dfb), unsafe_allow_html=True)
            if isaret_degisimi(fark_na) > 1:
                st.caption("Not: Fark akışında birden fazla işaret değişimi vardır; ΔİKO tekil olmayabilir, karar NBD ile teyit edilmelidir.")

            st.markdown(tablo_html(pd.DataFrame([
                {"Alternatif": alt_kucuk_ad, "İlk Yatırım (€)": f"{alt_a['capex_toplam']:,.0f}",
                 "NBD (€)": f"{alt_a['nbd']:,.0f}", "EDYK (€/yıl)": f"{alt_a['edyk']:,.0f}", "İKO": fmt_iko(alt_a["ivo"])},
                {"Alternatif": alt_buyuk_ad, "İlk Yatırım (€)": f"{alt_b['capex_toplam']:,.0f}",
                 "NBD (€)": f"{alt_b['nbd']:,.0f}", "EDYK (€/yıl)": f"{alt_b['edyk']:,.0f}", "İKO": fmt_iko(alt_b["ivo"])},
                {"Alternatif": "FARK (B − A)", "İlk Yatırım (€)": f"{ek_yatirim:+,.0f}", "NBD (€)": f"{delta_nbd:+,.0f}",
                 "EDYK (€/yıl)": f"{alt_b['edyk'] - alt_a['edyk']:+,.0f}", "İKO": "ΔİKO = " + fmt_iko(delta_iko)},
            ])), unsafe_allow_html=True)

            if delta_iko is not None and delta_iko >= sm:
                st.success(
                    f"**Karar (ΔİKO ≥ SM):** {alt_kucuk_ad} tekil İKO açısından {fmt_iko(alt_a['ivo'])} ile "
                    f"{alt_buyuk_ad} ({fmt_iko(alt_b['ivo'])}) karşısında farklı görünse de, ilave **{ek_yatirim:,.0f} €** "
                    f"yatırımın getirisi **ΔİKO = {fmt_iko(delta_iko)}** ile sermaye maliyetini (%{sm * 100:.2f}) aşmakta ve "
                    f"**{delta_nbd:+,.0f} €** ek NBD yaratmaktadır. Büyük yatırım (**{alt_buyuk_ad}**) tercih edilmelidir."
                )
            else:
                st.warning(
                    f"**Karar (ΔİKO < SM):** İlave **{ek_yatirim:,.0f} €** yatırımın artımlı getirisi (ΔİKO = {fmt_iko(delta_iko)}) "
                    f"%{sm * 100:.2f} sermaye maliyetinin altında kalmakta ve NBD'yi **{delta_nbd:,.0f} €** değiştirmektedir. "
                    f"Ek yatırım ekonomik olarak gerekçelendirilemez; **{alt_kucuk_ad}** tercih edilmelidir."
                )

        # --- GERİ ÖDEME, BAŞABAŞ, MALİYET EŞİTLEME ---
        with me_tab3:
            st.markdown("### ⚖️ Geri Ödeme Süresi, Başabaş Analizi ve Maliyet Eşitleme")
            g1, g2, g3 = st.columns(3)
            g1.metric("Basit (iskontosuz) Geri Ödeme", fmt_gos(res["gos_basit"], 2))
            g2.metric("İskontolu Geri Ödeme", fmt_gos(res["gos_isk"], 2))
            fark_gos = (res["gos_isk"] - res["gos_basit"]) if (res["gos_isk"] and res["gos_basit"]) else 0.0
            g3.metric("Paranın Zaman Değeri Farkı", f"+{fark_gos:.2f} yıl")
            if res["gos_isk"] is not None and res["gos_basit"] is not None:
                st.info(
                    f"Paranın zaman değeri ihmal edildiğinde yatırım **{res['gos_basit']:.2f} yılda** geri dönerken, "
                    f"%{res['iskonto_eff'] * 100:.2f} sermaye maliyeti dikkate alındığında süre **{res['gos_isk']:.2f} yıla** "
                    f"çıkmaktadır; tesis kalan ~{25.0 - res['gos_isk']:.1f} yıl boyunca net değer üretir."
                )

            st.divider()
            st.markdown("#### Başabaş Analizi — Eşdeğer Yıllık Üretim Bazında ($q_{BBN} = S / (p - d)$)")
            bb = basabas_analizi(res)
            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Eşdeğer Yıllık Sabit Maliyet (S)", f"{bb['S']:,.0f} €/yıl")
            b2.metric("Başabaş Üretimi (q_BBN)", f"{bb['q_bbn'] / 1000:,.0f} MWh/yıl")
            b3.metric("Ortalama Birim Değer (p)", f"{bb['p']:.4f} €/kWh")
            b4.metric("Emniyet Marjı", f"%{bb['emniyet_marji']:.1f}", "Kârlı bölge" if bb["emniyet_marji"] > 0 else "-Zarar")
            st.caption(
                f"Vergi öncesi, SM = %{res['iskonto'] * 100:.2f}. S, p ve eşdeğer yıllık üretim (q_eş = {bb['q_eq'] / 1000:,.0f} MWh/yıl) "
                f"aynı tabanda, iskontolu bugünkü değerlerin A/P(i, 25) ile yıllıklaştırılmasıyla bulunur. Kurulu bir tesiste "
                f"bakım, sigorta ve yenileme giderleri üretim miktarından bağımsız olduğundan değişken birim maliyet d ≈ 0 alınmıştır. "
                f"p, öz tüketim ve şebekeye satışın ağırlıklı ortalama birim değeridir; üretim düştüğünde önce düşük değerli şebeke "
                f"satışı azalacağından gerçek başabaş üretimi bu doğrusal tahminden bir miktar düşüktür."
            )
            q_eks = np.linspace(0, max(bb["q_eq"] * 1.25, bb["q_bbn"] * 1.25), 50)
            fig_bbn = go.Figure()
            fig_bbn.add_trace(go.Scatter(x=q_eks / 1000.0, y=bb["p"] * q_eks, mode="lines", name="Toplam gelir",
                                         line=dict(color="green", width=3)))
            fig_bbn.add_trace(go.Scatter(x=q_eks / 1000.0, y=bb["S"] + bb["d"] * q_eks, mode="lines", name="Toplam maliyet",
                                         line=dict(color="red", width=3)))
            fig_bbn.add_trace(go.Scatter(x=[bb["q_bbn"] / 1000.0], y=[bb["r_bbn"]], mode="markers+text",
                                         marker=dict(color="gold", size=12), text=[f"BBN ({bb['q_bbn'] / 1000:,.0f} MWh)"],
                                         textposition="top left", name="Başabaş"))
            fig_bbn.add_vline(x=bb["q_eq"] / 1000.0, line_dash="dot", line_color="cyan",
                              annotation_text=f"Eşdeğer yıllık üretim ({bb['q_eq'] / 1000:,.0f} MWh)")
            fig_bbn.update_layout(title="Başabaş Grafiği (eşdeğer yıllık bazda)", xaxis_title="Yıllık üretim (MWh)",
                                  yaxis_title="€/yıl", height=350, margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig_bbn, **GENIS)

            st.markdown("#### Temel Parametreler İçin Başabaş (NBD = 0) Eşikleri")
            taban_kw = dict(kwp=gecerli_kapasite, panels=toplam_panel, bess_kwh=float(bess_kapasite),
                            bess_birim_fiyat=float(bess_birim_cost), **ORTAK)
            es = esikler_onbellek(tuple(sorted(taban_kw.items())))

            def esik_satiri(ad, sonuc, taban_deger, donustur, birim, ust_aciklama):
                x, g_alt, g_ust = sonuc
                if x is None:
                    deger = ust_aciklama(g_alt, g_ust)
                    pay = "—"
                else:
                    deger = f"{donustur(x):.4f} {birim}" if birim in ("€/kWh", "€/Wp") else f"{donustur(x):,.0f} {birim}"
                    pay = f"%{(donustur(x) / taban_deger - 1) * 100:+.1f}"
                return {"Parametre": ad, "Mevcut Değer": (f"{taban_deger:.4f} {birim}" if birim in ("€/kWh", "€/Wp")
                                                         else f"{taban_deger:,.0f} {birim}"),
                        "NBD = 0 Eşiği": deger, "Mevcut Değere Göre Değişim": pay}

            satirlar_es = [
                esik_satiri("PV özgül yatırım maliyeti", es["capex"], res["ozgul_capex_pv"],
                            lambda x: x * res["ozgul_capex_pv"], "€/Wp",
                            lambda a, b: "Aralıkta eşik yok"),
                esik_satiri("Şebekeye satış birim bedeli (1. yıl)", es["satis"], TARIFE_SATIS_Y1,
                            lambda x: x, "€/kWh",
                            lambda a, b: f"Satış bedeli 0 iken bile NBD = {a:,.0f} € (eşik yok)" if a > 0 else "Aralıkta eşik yok"),
                esik_satiri("Özgül verim", es["verim"], OZGUL_VERIM,
                            lambda x: x * OZGUL_VERIM, "kWh/kWp",
                            lambda a, b: "Aralıkta eşik yok"),
                (esik_satiri("İkili anlaşma (PPA) fiyatı (1. yıl)", es["ppa"], ppa_fiyati,
                             lambda x: x, "€/kWh",
                             lambda a, b: f"PPA fiyatı 0 iken bile NBD = {a:,.0f} € (eşik yok)" if a > 0 else "Aralıkta eşik yok")
                 if is_modeli == "esco" else
                 esik_satiri("Öz tüketim birim değeri (1. yıl)", es["oztuk"], TARIFE_OZTUK_Y1,
                             lambda x: x, "€/kWh",
                             lambda a, b: f"Birim değer 0 iken bile NBD = {a:,.0f} € (eşik yok)" if a > 0 else "Aralıkta eşik yok")),
            ]
            st.markdown(tablo_html(pd.DataFrame(satirlar_es)), unsafe_allow_html=True)
            st.caption("Her eşik, diğer tüm parametreler sabitken NBD'yi sıfırlayan değerdir (aktif iş modeli ve sermaye maliyetiyle).")

            st.markdown("#### Maliyet Eşitleme: Şebekeden Alım ve GES")
            i_me = res["iskonto"] if is_modeli == "esco" else res["iskonto_eff"]
            yillar_me = list(range(0, 26))
            sebeke_kum, ges_kum = [0.0], []
            s_acc = 0.0
            tb = res["tablo"]
            if is_modeli == "esco":
                g_acc = 0.0
                ad2 = "Alternatif 2: ESCO'dan ikili anlaşma ile alım (bugünkü değer)"
            else:
                g_acc = res["capex_toplam"]
                ad2 = "Alternatif 2: GES net maliyeti (CAPEX + OPEX + yenileme + vergi − satış)"
            ges_kum.append(g_acc)
            for yil in range(1, 26):
                row = tb.iloc[yil]
                d = 1.0 / ((1.0 + i_me) ** yil)
                s_acc += row["Fatura Değeri (Tarife)"] * d
                if is_modeli == "esco":
                    g_acc += row["PPA Geliri"] * d
                else:
                    g_acc += (row["İşletme Gideri"] + row["Yenileme Yatırımı"] + row["Vergiler"] - row["Elektrik Satışı"]) * d
                sebeke_kum.append(s_acc)
                ges_kum.append(g_acc)
            fig_me = go.Figure()
            fig_me.add_trace(go.Scatter(x=yillar_me, y=sebeke_kum, mode="lines+markers",
                                        name="Alternatif 1: Şebekeden alım (fatura bugünkü değeri)", line=dict(color="crimson", width=3)))
            fig_me.add_trace(go.Scatter(x=yillar_me, y=ges_kum, mode="lines+markers", name=ad2,
                                        line=dict(color="mediumseagreen", width=3)))
            fig_me.update_layout(title="İskontolu Kümülatif Maliyet Karşılaştırması", xaxis_title="Yıl", yaxis_title="€",
                                 height=340, margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig_me, **GENIS)
            st.caption(
                f"25 yıl sonunda GES alternatifi, aynı enerjinin şebekeden alınmasına göre bugünkü değerle "
                f"**{sebeke_kum[-1] - ges_kum[-1]:,.0f} €** maliyet avantajı sağlar"
                + (" (üniversite perspektifi, SM = i)." if is_modeli == "esco" else "; iki eğrinin kesişimi iskontolu geri ödeme yılıdır.")
            )

        # --- AMORTİSMAN VE VERGİ SONRASI İKO ---
        with me_tab4:
            st.markdown("### 📉 Amortisman Yöntemleri ve Vergi Sonrası İKO")
            st.markdown(
                "Güneş enerjisi santrali için **10 yıllık** amortisman süresi ve **0 €** hurda değeri esas alınmıştır. "
                "Doğrusal (DA), Yıllar Toplamı (YTAA) ve Azalan Bakiyelerden Doğrusala Geçişli Karma yöntemlerin vergi sonrası "
                "nakit akışı ve İKO üzerindeki etkileri aşağıda karşılaştırılmıştır. Kamu modelinde vergi olmadığından "
                "amortisman nakit akışını etkilemez."
            )
            if vergi_orani == 0:
                st.caption(
                    f"Aktif model vergisizdir. Vergi sonrası karşılaştırmalar referans olarak **%{ref_vergi_yuzde}** kurumlar "
                    f"vergisi ve ticari öz tüketim modeliyle gösterilir."
                )
            i_ref_vs = iskonto_orani  # %100 öz kaynak: vergi sonrası da öz kaynak sermaye maliyeti
            amort_taban = res["capex_toplam"] / (1.0 + res["kdv_orani"])  # vergili işletme KDV'yi indirir

            da_p, da_dd = amortisman_programi(amort_taban, VUK_OMUR, "Doğrusal (DA)")
            ytaa_p, ytaa_dd = amortisman_programi(amort_taban, VUK_OMUR, "YTAA")
            karma_p, karma_dd = amortisman_programi(amort_taban, VUK_OMUR, "Karma")
            bd = lambda p: sum(x / ((1.0 + i_ref_vs) ** (t + 1)) for t, x in enumerate(p))
            a1, a2, a3 = st.columns(3)
            a1.metric("Vergi kalkanı BD — DA", f"{ref_vergi_orani * bd(da_p):,.0f} €", "Standart")
            a2.metric("Vergi kalkanı BD — YTAA", f"{ref_vergi_orani * bd(ytaa_p):,.0f} €",
                      f"+{ref_vergi_orani * (bd(ytaa_p) - bd(da_p)):,.0f} € (teorik)")
            a3.metric("Vergi kalkanı BD — Karma", f"{ref_vergi_orani * bd(karma_p):,.0f} €",
                      f"+{ref_vergi_orani * (bd(karma_p) - bd(da_p)):,.0f} €")
            st.info(
                f"Üç yöntem de 10 yılda aynı toplam tutarı (**{amort_taban:,.0f} €**, KDV hariç) giderleştirir; ilk yıllarda daha "
                f"yüksek pay ayıran yöntemler vergi ödemelerini öteleyerek daha yüksek bugünkü değerli vergi kalkanı sağlar "
                f"(t = %{ref_vergi_yuzde}, SM = %{i_ref_vs * 100:.3f}). Uygulamada izin verilen yöntemler arasında en avantajlısı "
                f"azalan bakiyelerden doğrusala geçişli karma yöntemdir; YTAA teorik karşılaştırma amacıyla gösterilmiştir."
            )
            fig_dd = go.Figure()
            y_am = list(range(0, 11))
            fig_dd.add_trace(go.Scatter(x=y_am, y=[amort_taban] + da_dd, mode="lines+markers", name="Doğrusal (DA)"))
            fig_dd.add_trace(go.Scatter(x=y_am, y=[amort_taban] + ytaa_dd, mode="lines+markers", name="YTAA"))
            fig_dd.add_trace(go.Scatter(x=y_am, y=[amort_taban] + karma_dd, mode="lines+markers", name="Karma"))
            fig_dd.update_layout(title="Defter Değeri Eğrileri (10 yıl)", xaxis_title="Yıl", yaxis_title="Defter değeri (€)",
                                 height=330, margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig_dd, **GENIS)

            st.divider()
            st.markdown("### 🏛️ Vergi Öncesi ve Vergi Sonrası İKO, Vergi Kalkanı")
            vs_model = is_modeli if is_modeli != "kamu" else "ticari"
            kw_temel = dict(bess_kwh=bess_kapasite, bess_birim_fiyat=bess_birim_cost, inv_yenileme_modu=inv_mod_kod,
                            iskonto=iskonto_orani, ppa_fiyati=ppa_fiyati)
            r_vs =simulasyon_hesapla(gecerli_kapasite, toplam_panel, is_modeli=vs_model, vergi_orani=ref_vergi_orani,
                                      amortisman_yontemi=amort_kod, **kw_temel)
            iko_vo = r_vs["ivo_vo"]
            iko_vs = r_vs["ivo"]
            v1, v2, v3, v4 = st.columns(4)
            v1.metric("Vergi Öncesi İKO", fmt_iko(iko_vo), f"SM = %{iskonto_yuzde:.2f}")
            v2.metric(f"Vergi Sonrası İKO (%{ref_vergi_yuzde})", fmt_iko(iko_vs), f"SM = %{i_ref_vs * 100:.3f}")
            v3.metric("Amortisman Vergi Kalkanı (nominal)", f"{r_vs['vergi_kalkani_top']:,.0f} €", amort_secim)
            v4.metric("Vergi Kalkanı Bugünkü Değeri", f"{r_vs['vergi_kalkani_pv']:,.0f} €", f"SM = %{i_ref_vs * 100:.3f}")
            st.caption(
                f"Vergi öncesi ve vergi sonrası İKO aynı öz kaynak sermaye maliyetiyle (i) karşılaştırılır (%100 öz kaynak, "
                f"borç faizi vergi kalkanı yok). Model: {IS_MODELI_ADLARI[vs_model]}. Zarar mahsubu KVK Md. 9 uyarınca en fazla 5 yıl "
                f"(süresi dolan zarar: {r_vs['suresi_dolan_zarar']:,.0f} €)."
            )
            if iko_vo is not None and iko_vs is not None:
                kabul_vo = iko_vo >= iskonto_orani
                kabul_vs = iko_vs >= i_ref_vs
                if kabul_vo and not kabul_vs:
                    st.error(
                        f"**Kritik Karar Uyarısı:** Vergi öncesi İKO (%{iko_vo * 100:.2f}) sermaye maliyetini (%{iskonto_yuzde:.2f}) "
                        f"aşarken, vergi sonrası İKO (%{iko_vs * 100:.2f}) öz kaynak sermaye maliyetinin (%{i_ref_vs * 100:.3f}) "
                        f"altında kalmaktadır. Vergiye tabi bir yatırımcı için proje bu koşullarda reddedilmelidir."
                    )
                elif kabul_vs:
                    st.success(
                        f"**Vergi Sonrası Değerlendirme:** %{ref_vergi_yuzde} kurumlar vergisi ve {amort_secim} amortisman sonrası "
                        f"İKO %{iko_vo * 100:.2f}'den %{iko_vs * 100:.2f}'ye gerilemekte, ancak öz kaynak sermaye maliyetinin "
                        f"(%{i_ref_vs * 100:.3f}) üzerinde kalmaktadır. Amortisman, bugünkü değerle **{r_vs['vergi_kalkani_pv']:,.0f} €** "
                        f"vergi kalkanı sağlar; yatırım vergiye tabi bir yatırımcı için de kabul edilebilirdir."
                    )
                else:
                    st.warning("Hem vergi öncesi hem vergi sonrası İKO ilgili sermaye maliyetlerinin altındadır; yatırım reddedilmelidir.")

            oran_eksen = np.linspace(0.0, 0.25, 51)
            nbd_vo_egri = [sum(cf / ((1.0 + r) ** t) for t, cf in enumerate(r_vs["nakit_akislari_vo"])) for r in oran_eksen]
            nbd_vs_egri = [sum(cf / ((1.0 + r) ** t) for t, cf in enumerate(r_vs["nakit_akislari"])) for r in oran_eksen]
            fig_vs = go.Figure()
            fig_vs.add_trace(go.Scatter(x=oran_eksen * 100.0, y=nbd_vo_egri, mode="lines", name="Vergi öncesi NBD",
                                        line=dict(color="mediumseagreen", width=3)))
            fig_vs.add_trace(go.Scatter(x=oran_eksen * 100.0, y=nbd_vs_egri, mode="lines",
                                        name=f"Vergi sonrası NBD (%{ref_vergi_yuzde}, {amort_secim})",
                                        line=dict(color="darkorange", width=3)))
            fig_vs.add_hline(y=0, line_dash="dash", line_color="red")
            fig_vs.add_vline(x=iskonto_yuzde, line_dash="dot", line_color="gray", annotation_text=f"SM (%{iskonto_yuzde:.2f})")
            fig_vs.add_vline(x=i_ref_vs * 100.0, line_dash="dot", line_color="orange",
                             annotation_text=f"SM (%{i_ref_vs * 100:.2f})", annotation_position="bottom right")
            fig_vs.update_layout(title="Vergi Öncesi ve Vergi Sonrası NBD(i) Eğrileri", xaxis_title="İskonto oranı (%)",
                                 yaxis_title="NBD (€)", height=360, margin=dict(t=45, b=10, l=10, r=10))
            st.plotly_chart(fig_vs, **GENIS)

            st.markdown(f"#### Vergi Sonrası Nakit Akışı Tablosu (%{ref_vergi_yuzde}, {amort_secim})")
            st.caption(
                "(1) Vergi Öncesi N.A. = Gelir − OPEX − Yenileme Yatırımı | "
                "(3) Vergiye Tabi Gelir = Gelir − OPEX − (2) Amortisman − Mahsup Edilen Zarar "
                "(12. yıl yenileme yatırımı matrahtan doğrudan düşülmez; aktifleştirilip 10 yıl amorti edilir) | "
                "(4) = t × (3) | (5) = (1) − (4)"
            )
            df_vs5 = r_vs["tablo"][["Yıl", "Vergi Öncesi N.A.", "Yenileme Yatırımı", "Amortisman Payı", "Mahsup Edilen Zarar",
                                    "Vergiye Tabi Gelir", "Vergiler", "Yıllık Net Nakit Akışı"]].copy()
            df_vs5.columns = ["Yıl", "(1) Vergi Öncesi N.A. (€)", "Yenileme Yatırımı (€)", "(2) Amortisman (€)",
                              "Mahsup Edilen Zarar (€)", "(3) Vergiye Tabi Gelir (€)",
                              f"(4) Kurumlar Vergisi %{ref_vergi_yuzde} (€)", "(5) Vergi Sonrası N.A. (€)"]
            for col in df_vs5.columns:
                df_vs5[col] = df_vs5[col].astype(int).astype(str) if col == "Yıl" else df_vs5[col].apply(lambda x: f"{x:,.0f}")
            st.markdown(tablo_html(df_vs5), unsafe_allow_html=True)

            st.divider()
            st.markdown(f"#### Amortisman Yöntemi Karşılaştırması (%{ref_vergi_yuzde} vergi, {IS_MODELI_ADLARI[vs_model]})")
            karsi = []
            for ad, kod in (("Doğrusal (DA)", "Doğrusal (DA)"), ("Karma (Azalan Bakiyeler → DA)", "Karma"), ("YTAA (teorik)", "YTAA")):
                rr = simulasyon_hesapla(gecerli_kapasite, toplam_panel, is_modeli=vs_model, vergi_orani=ref_vergi_orani,
                                        amortisman_yontemi=kod, **kw_temel)
                karsi.append({"Amortisman": ad, "NBD @ SM (€)": f"{rr['nbd']:,.0f}", "Vergi Sonrası İKO": fmt_iko(rr["ivo"]),
                              "İskontolu Geri Ödeme": fmt_gos(rr["gos_isk"]), "Toplam Vergi (€)": f"{rr['toplam_vergi']:,.0f}",
                              "Vergi Kalkanı BD (€)": f"{rr['vergi_kalkani_pv']:,.0f}"})
            st.markdown(tablo_html(pd.DataFrame(karsi)), unsafe_allow_html=True)

        # --- İŞ MODELLERİ ---
        with me_tab5:
            st.markdown("### 🏛️ İş Modelleri: Kamu / Ticari Öz Tüketim / ESCO–PPA")
            st.markdown(
                "- **Kamu / ETÜ:** Üniversite öz kaynağıyla yatırım yapar; kurumlar vergisi yoktur. Fatura tasarrufu ve şebekeye "
                "satış geliri üniversiteye kalır.\n"
                "- **Ticari öz tüketim / iktisadi işletme:** Aynı nakit akışı vergiye tabi bir işletme için hesaplanır; öz tüketim "
                "tasarrufu gider azaltımı yoluyla vergi matrahını artırır.\n"
                f"- **ESCO / PPA:** Yatırımcı santrali kurar ve işletir; öz tüketilen enerjiyi ikili anlaşma fiyatıyla "
                f"(**{ppa_fiyati:.3f} €/kWh**, yıllık %{ENFLASYON * 100:.0f} artış) üniversiteye satar, fazlasını şebekeye satar. "
                f"Üniversite yatırım yapmaz; perakende birim maliyet ile anlaşma fiyatı arasındaki farkı tasarruf eder."
            )
            st.caption(f"Vergili modellerde kurumlar vergisi %{ref_vergi_yuzde}, SM = %{i_ref_vs * 100:.3f}; üniversite tasarrufu SM = %{iskonto_yuzde:.2f} ile iskontolanır.")
            r_kamu = simulasyon_hesapla(gecerli_kapasite, toplam_panel, is_modeli="kamu", amortisman_yontemi=amort_kod, **kw_temel)
            r_tic = simulasyon_hesapla(gecerli_kapasite, toplam_panel, is_modeli="ticari", vergi_orani=ref_vergi_orani,
                                       amortisman_yontemi=amort_kod, **kw_temel)
            r_esc = simulasyon_hesapla(gecerli_kapasite, toplam_panel, is_modeli="esco", vergi_orani=ref_vergi_orani,
                                       amortisman_yontemi=amort_kod, **kw_temel)
            ozet = []
            for ad, rr in (("Kamu / ETÜ", r_kamu), ("Ticari öz tüketim", r_tic), ("ESCO / PPA — yatırımcı", r_esc)):
                ozet.append({"Model": ad, "Sermaye Maliyeti": f"%{rr['iskonto_eff'] * 100:.3f}",
                             "Yatırımcı NBD (€)": f"{rr['nbd']:,.0f}", "Vergi Öncesi İKO": fmt_iko(rr["ivo_vo"]),
                             "Vergi Sonrası İKO": fmt_iko(rr["ivo"]) if rr["vergi_orani"] > 0 else "—",
                             "İskontolu Geri Ödeme": fmt_gos(rr["gos_isk"]), "Toplam Vergi (€)": f"{rr['toplam_vergi']:,.0f}",
                             "Üniversite Net Faydası, BD (€)": f"{rr['nbd']:,.0f}" if rr is r_kamu else
                             (f"{r_esc['univ_nbd']:,.0f}" if rr is r_esc else "—")})
            st.markdown(tablo_html(pd.DataFrame(ozet)), unsafe_allow_html=True)
            st.caption(
                "Farklı sermaye maliyetleriyle hesaplanan NBD'ler doğrudan karşılaştırılmamalıdır; her model kendi İKO'su ile "
                "kendi sermaye maliyeti üzerinden değerlendirilir."
            )

            e1, e2, e3, e4 = st.columns(4)
            e1.metric("ESCO Vergi Sonrası İKO", fmt_iko(r_esc["ivo"]), f"SM = %{r_esc['iskonto_eff'] * 100:.3f}")
            e2.metric("ESCO NBD", f"{r_esc['nbd']:,.0f} €")
            e3.metric("Üniversite 25 Yıllık Net Tasarruf (nominal)", f"{r_esc['univ_toplam']:,.0f} €")
            e4.metric("Üniversite Net Tasarrufu (BD)", f"{r_esc['univ_nbd']:,.0f} €", f"Kamu modeli NBD: {r_kamu['nbd']:,.0f} €")

            st.markdown("#### ESCO / PPA Yatırımcı Nakit Akışı")
            df_e = r_esc["tablo"][["Yıl", "Elektrik Satışı", "PPA Geliri", "İşletme Gideri", "Yenileme Yatırımı",
                                   "Amortisman Payı", "Vergiye Tabi Gelir", "Vergiler", "Yıllık Net Nakit Akışı",
                                   "Birikmiş İskontolu Kâr"]].copy()
            for col in df_e.columns:
                df_e[col] = df_e[col].astype(int).astype(str) if col == "Yıl" else df_e[col].apply(lambda x: f"{x:,.0f}")
            st.markdown(tablo_html(df_e), unsafe_allow_html=True)

            st.markdown("#### Üniversitenin Fatura Tasarrufu (ESCO / PPA)")
            df_u = r_esc["tablo"][["Yıl", "Öz Tüketim (kWh)", "Fatura Değeri (Tarife)", "PPA Geliri", "Üniversite Net Tasarrufu"]].copy()
            df_u.columns = ["Yıl", "Öz Tüketim (kWh)", "Şebekeden Alınsaydı (€)", "ESCO'ya Ödenen (€)", "Net Tasarruf (€)"]
            df_u = df_u[df_u["Yıl"] > 0]
            for col in df_u.columns:
                df_u[col] = df_u[col].astype(int).astype(str) if col == "Yıl" else df_u[col].apply(lambda x: f"{x:,.0f}")
            st.markdown(tablo_html(df_u), unsafe_allow_html=True)

        # --- İNVERTÖR YENİLEME ---
        with me_tab6:
            inv_p = res["capex_inv_ekipman"] + res["capex_inv_kurulum"]
            st.markdown("### 🔄 İnvertör Yenileme Analizi (Ekonomik Ömür ve Vergi Etkisi)")
            st.markdown(
                f"PV modüllerin ekonomik ömrü 25 yıl iken dizi invertörlerinin ({res['inv_dagilim']}; yenileme yatırımı = ekipman "
                f"{res['capex_inv_ekipman']:,.0f} € + kurulum {res['capex_inv_kurulum']:,.0f} € = **{inv_p:,.0f} €**) tipik ekonomik "
                f"ömrü 10–12 yıldır. Aşağıda önce marjinal maliyete dayalı yenileme zamanı, "
                f"ardından vergi öncesi ve vergi sonrası elde tutma / yenileme kararı analiz edilmiştir."
            )
            with st.expander("Parametrik varsayımlar (örnek değerler — saha ve üretici verisiyle güncellenmelidir)", expanded=False):
                pc1, pc2, pc3 = st.columns(3)
                with pc1:
                    n_omur = st.slider("Aday invertör ekonomik ömrü (yıl)", 8, 15, 12, 1)
                    ariza_baz = st.slider("9. yıl arıza ve kesinti maliyeti (ekipman bedelinin %'si)", 1.0, 10.0, 4.5, 0.5) / 100.0
                with pc2:
                    ariza_artis = st.slider("Arıza maliyeti yıllık artış katsayısı", 1.05, 1.60, 1.32, 0.01)
                    hurda_baz = st.slider("9. yıl piyasa/hurda değeri (%)", 0.0, 30.0, 18.0, 1.0) / 100.0
                with pc3:
                    hurda_dusus = st.slider("Piyasa değeri yıllık düşüşü (puan)", 0.0, 6.0, 3.0, 0.5) / 100.0
                    yeni_bakim = st.slider("Aday invertör yıllık bakım + sigorta (%)", 0.5, 5.0, 1.93, 0.01) / 100.0
                    eski_bakim = st.slider("Mevcut invertör yıllık bakım (%)", 1.0, 12.0, 6.0, 0.5,
                                           help=f"Sigorta hariç; elde tutma seçeneğine PVsyst VC2 sigorta oranı "
                                                f"%{INV_SIGORTA_ORANI * 100:.2f} ayrıca eklenir (aday invertörün %1,93'ü "
                                                f"= %1,50 bakım + %0,43 sigorta).") / 100.0

            aday_edym = inv_p * faktor_a_p(iskonto_orani, n_omur) + inv_p * yeni_bakim
            yillar_yen = list(range(9, 16))
            eski_marjinal = []
            for y in yillar_yen:
                ariza = inv_p * ariza_baz * (ariza_artis ** (y - 9))
                hurda_onceki = max(0.0, inv_p * (hurda_baz - hurda_dusus * (y - 9)))
                hurda_sonraki = max(0.0, inv_p * (hurda_baz - hurda_dusus * (y - 8)))
                eski_marjinal.append(ariza + (hurda_onceki - hurda_sonraki) + hurda_onceki * iskonto_orani)
            asim_yili = next((y for y, m in zip(yillar_yen, eski_marjinal) if m > aday_edym), None)

            yc1, yc2, yc3 = st.columns(3)
            yc1.metric("Aday İnvertör Yatırımı", f"{inv_p:,.0f} € ({inv_sayisi} adet)")
            yc2.metric(f"Aday İnvertör EDYM ({n_omur} yıl)", f"{aday_edym:,.0f} €/yıl")
            if asim_yili is not None:
                yc3.metric("Önerilen Yenileme Zamanı", f"{asim_yili - 1}. yıl sonu", f"{asim_yili}. yılda marjinal maliyet > EDYM")
            else:
                yc3.metric("Önerilen Yenileme Zamanı", "15. yıldan sonra", "İncelenen aralıkta eşik aşılmıyor")

            fig_yen = go.Figure()
            fig_yen.add_trace(go.Scatter(x=yillar_yen, y=eski_marjinal, mode="lines+markers",
                                         name="Mevcut invertör yıllık marjinal maliyeti", line=dict(color="crimson", width=3)))
            fig_yen.add_hline(y=aday_edym, line_dash="dash", line_color="mediumseagreen",
                              annotation_text=f"Aday invertör EDYM ({aday_edym:,.0f} €/yıl)")
            fig_yen.update_layout(title="Yenileme Karar Grafiği (parametrik varsayımlarla)", xaxis_title="İşletme yılı",
                                  yaxis_title="€/yıl", height=340, margin=dict(t=40, b=10, l=10, r=10))
            st.plotly_chart(fig_yen, **GENIS)
            st.caption("Marjinal maliyet = arıza/kesinti maliyeti + bir yıllık piyasa değeri kaybı + piyasa değerinin sermaye maliyeti. "
                       "Katsayılar örnek varsayımdır ve yukarıdaki panelden değiştirilebilir.")

            st.divider()
            st.markdown("#### 🧾 Mevcut İnvertörü Elde Tutma ve Yenileme (Vergi Öncesi ve Vergi Sonrası)")
            yp1, yp2, yp3 = st.columns(3)
            with yp1:
                deg_yili = st.slider("İnceleme yılı (mevcut invertör yaşı)", 6, 12, 8, 1)
            with yp2:
                durus_kaybi_pct = st.slider("Mevcut invertör yıllık duruş / verim kaybı (gelirin %'si)", 1.0, 10.0, 4.5, 0.5)
            with yp3:
                hurda_pct = st.slider("Mevcut invertör ikinci el / hurda değeri (%)", 0.0, 15.0, 5.0, 1.0)

            # Vergi etkisi vergiye tabi (KDV'yi indiren) referans işletme için hesaplanır: aktif model Kamu ise Ticari
            # öz tüketim modeli (KDV hariç ekipman bedeli ve 0,1000 €/kWh öz tüketim değeri) referans alınır.
            if res["is_modeli"] == "kamu":
                r_ref_inv = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kwh=bess_kapasite,
                                               bess_birim_fiyat=bess_birim_cost,
                                               **{**ORTAK, "is_modeli": "ticari", "vergi_orani": ref_vergi_orani})
            else:
                r_ref_inv = res
            inv_p_vs = r_ref_inv["capex_inv_ekipman"] + r_ref_inv["capex_inv_kurulum"]
            satir = r_ref_inv["tablo"].iloc[min(deg_yili, 25)]
            yillik_gelir_baz = float(satir["Elektrik Satışı"] + satir["Fatura Değeri (Tarife)"])
            yeni_inv_masraf = inv_p_vs * yeni_bakim
            eski_inv_masraf = inv_p_vs * eski_bakim + yillik_gelir_baz * (durus_kaybi_pct / 100.0) + inv_p_vs * INV_SIGORTA_ORANI
            if res["is_modeli"] == "kamu" and res["kdv_orani"] > 0:
                st.caption(f"Vergi karşılaştırması KDV'yi indiren referans ticari işletme için yapılır: aday yatırım "
                           f"{inv_p_vs:,.0f} € (KDV hariç).")

            ya = invertor_yenileme_vergi_analizi(
                inv_p=inv_p_vs, degerlendirme_yili=deg_yili, eski_yillik_masraf=eski_inv_masraf,
                yeni_yillik_masraf=yeni_inv_masraf, piyasa_hurda_orani=hurda_pct / 100.0,
                vergi_orani=ref_vergi_orani, i_vo=iskonto_orani, n_analiz=n_omur
            )
            s1, s2, s3, s4 = st.columns(4)
            s1.metric(f"{deg_yili}. Yıl Defter Değeri", f"{ya['dd_eski']:,.0f} €", f"Kalan amortisman: {ya['kalan_vuk_yil']} yıl")
            s2.metric("Piyasa / Hurda Değeri", f"{ya['piyasa_eski_t0']:,.0f} €")
            if ya["sermaye_farki"] >= 0:
                s3.metric("Sermaye Kaybı (DD − Piyasa)", f"{ya['sermaye_farki']:,.0f} €", f"Vergi kazancı: +{ya['vergi_etkisi_t0']:,.0f} €")
            else:
                s3.metric("Sermaye Kazancı (Piyasa − DD)", f"{abs(ya['sermaye_farki']):,.0f} €", f"Vergi yükü: {ya['vergi_etkisi_t0']:,.0f} €")
            s4.metric("Mevcut İnvertörün Vergi Sonrası Değeri", f"{ya['vsd_eski_t0']:,.0f} €", "t = 0 fırsat maliyeti")

            karar_vo = "Yenile" if (ya["delta_ivo_vo"] is not None and ya["delta_ivo_vo"] >= iskonto_orani) else "Elde tut"
            karar_vs = "Yenile" if (ya["delta_ivo_vs"] is not None and ya["delta_ivo_vs"] >= ya["i_vs"]) else "Elde tut"
            st.markdown(tablo_html(pd.DataFrame([
                {"Analiz": f"Vergi öncesi (SM = %{iskonto_yuzde:.2f})", "Mevcut EDYM (€/yıl)": f"{ya['edym_a_vo']:,.0f}",
                 "Aday EDYM (€/yıl)": f"{ya['edym_b_vo']:,.0f}", "ΔİKO": fmt_iko(ya["delta_ivo_vo"]), "Karar": karar_vo},
                {"Analiz": f"Vergi sonrası %{ref_vergi_yuzde} (SM = %{ya['i_vs'] * 100:.3f})", "Mevcut EDYM (€/yıl)": f"{ya['edym_a_vs']:,.0f}",
                 "Aday EDYM (€/yıl)": f"{ya['edym_b_vs']:,.0f}", "ΔİKO": fmt_iko(ya["delta_ivo_vs"]), "Karar": karar_vs},
            ])), unsafe_allow_html=True)
            st.caption(f"Analiz ufku ve aday invertör EDYM'si aynı ekonomik ömürle ({n_omur} yıl) hesaplanır.")
            if karar_vs == "Yenile":
                st.success(
                    f"**Yenileme Kararı ({deg_yili}. yıl):** Mevcut invertörlerin yıllık bakım ve duruş maliyeti (**{eski_inv_masraf:,.0f} €/yıl**), "
                    f"aday invertörlerin işletme maliyetinin (**{yeni_inv_masraf:,.0f} €/yıl**) belirgin biçimde üzerindedir. Vergi sonrası "
                    f"ΔİKO ({fmt_iko(ya['delta_ivo_vs'])} ≥ %{ya['i_vs'] * 100:.3f}) ve EDYM karşılaştırması yenilemeyi desteklemektedir."
                )
            else:
                st.warning(
                    f"**Yenileme Kararı ({deg_yili}. yıl):** Vergi öncesi ΔİKO ({fmt_iko(ya['delta_ivo_vo'])}) ve vergi sonrası ΔİKO "
                    f"({fmt_iko(ya['delta_ivo_vs'])}) ilgili sermaye maliyetlerinin altındadır; mevcut invertörlerin elde tutulması daha ekonomiktir."
                )

            st.divider()
            st.markdown("#### Yenileme Modeli Karşılaştırması: Gerçekçi Yenileme ve PVsyst VC2 Mutabakat Modu")
            kw_mod = dict(bess_kwh=bess_kapasite, bess_birim_fiyat=bess_birim_cost, iskonto=iskonto_orani,
                          vergi_orani=vergi_orani, amortisman_yontemi=amort_kod, is_modeli=is_modeli, ppa_fiyati=ppa_fiyati)
            r_gr = simulasyon_hesapla(gecerli_kapasite, toplam_panel, inv_yenileme_modu="gercek", **kw_mod)
            r_pv = simulasyon_hesapla(gecerli_kapasite, toplam_panel, inv_yenileme_modu="pvsyst", **kw_mod)
            st.markdown(tablo_html(pd.DataFrame([
                {"Yenileme Modeli": f"Gerçekçi: 12. yıl ekipman + kurulum ({res['capex_inv_ekipman'] + res['capex_inv_kurulum']:,.0f} € + enflasyon)",
                 "NBD (€)": f"{r_gr['nbd']:,.0f}", "İKO": fmt_iko(r_gr["ivo"]), "İskontolu Geri Ödeme": fmt_gos(r_gr["gos_isk"]),
                 "25 Yılda Yenileme Harcaması (€)": f"{r_gr['toplam_yenileme']:,.0f}"},
                {"Yenileme Modeli": "PVsyst VC2 girdisi: 12. ve 25. yılda ekipman/12 işletme gideri",
                 "NBD (€)": f"{r_pv['nbd']:,.0f}", "İKO": fmt_iko(r_pv["ivo"]), "İskontolu Geri Ödeme": fmt_gos(r_pv["gos_isk"]),
                 "25 Yılda Yenileme Harcaması (€)": f"{sum((r_pv['capex_inv_ekipman'] / 12.0) * (1 + ENFLASYON) ** (y - 1) for y in (12, 25)):,.0f}"},
            ])), unsafe_allow_html=True)

# ==============================================================================
# RİSK VE DUYARLILIK ANALİZİ
# ==============================================================================
elif gorunum == "Risk ve Duyarlılık Analizi":
    st.header("Risk ve Duyarlılık Analizi")
    if res is None:
        st.warning("Lütfen sol menüden en az bir uygun bina seçin.")
    else:
        st.success(f"Aktif değerlendirme: {len(gecerli_bina_isimleri)} bina ({gecerli_kapasite:,.2f} kWp) | {model_ozeti_satiri()}")

        # --- TORNADO ---
        st.markdown("### 🌪️ Tek Yönlü Duyarlılık (Tornado) Analizi")
        st.markdown(
            "Her parametre, diğerleri baz değerinde tutularak kötümser ve iyimser bant değerine çekilmiş; NBD ve İKO'daki "
            "değişim, salınım büyüklüğüne göre sıralanmıştır."
        )
        tor = tornado_onbellek(TABAN_OGELER, is_modeli == "esco")
        satir_t = tor["satirlar"]
        tt1, tt2 = st.tabs(["NBD", "İKO"])

        def tornado_grafigi(anahtar_k, anahtar_i, taban, olcek, birim, baslik):
            sira = list(reversed(satir_t))
            etiketler = [s["Parametre"] for s in sira]
            kot = [(s[anahtar_k] if s[anahtar_k] is not None else np.nan) for s in sira]
            iyi = [(s[anahtar_i] if s[anahtar_i] is not None else np.nan) for s in sira]
            fig = go.Figure()
            fig.add_trace(go.Bar(y=etiketler, x=[(k - taban) * olcek for k in kot], base=taban * olcek, orientation="h",
                                 name="Kötümser bant", marker_color="#C0392B",
                                 customdata=[s["Kötümser değer"] for s in sira],
                                 hovertemplate="%{y}<br>Değer: %{customdata}<br>Sonuç: %{x:,.2f}<extra></extra>"))
            fig.add_trace(go.Bar(y=etiketler, x=[(i - taban) * olcek for i in iyi], base=taban * olcek, orientation="h",
                                 name="İyimser bant", marker_color="#27AE60",
                                 customdata=[s["İyimser değer"] for s in sira],
                                 hovertemplate="%{y}<br>Değer: %{customdata}<br>Sonuç: %{x:,.2f}<extra></extra>"))
            fig.add_vline(x=taban * olcek, line_color="white", line_dash="dash",
                          annotation_text=f"Baz: {taban * olcek:,.{2 if olcek == 100 else 0}f} {birim}")
            fig.update_layout(barmode="overlay", title=baslik, xaxis_title=birim, height=420,
                              margin=dict(t=45, b=10, l=10, r=10), legend=dict(orientation="h"))
            return fig

        with tt1:
            st.plotly_chart(tornado_grafigi("NBD kötümser", "NBD iyimser", tor["taban_nbd"], 1.0, "€",
                                            "NBD Tornado Diyagramı"), **GENIS)
        with tt2:
            if tor["taban_iko"] is not None:
                st.plotly_chart(tornado_grafigi("İKO kötümser", "İKO iyimser", tor["taban_iko"], 100.0, "%",
                                                "İKO Tornado Diyagramı"), **GENIS)
                st.caption("Sermaye maliyeti İKO'yu değiştirmez; yalnızca karşılaştırma eşiğini kaydırır.")
        st.markdown(tablo_html(pd.DataFrame([{
            "Sıra": k + 1, "Parametre": s["Parametre"], "Kötümser Değer": s["Kötümser değer"], "İyimser Değer": s["İyimser değer"],
            "NBD Kötümser (€)": f"{s['NBD kötümser']:,.0f}", "NBD İyimser (€)": f"{s['NBD iyimser']:,.0f}",
            "NBD Salınımı (€)": f"{s['NBD salınımı']:,.0f}", "İKO Kötümser": fmt_iko(s["İKO kötümser"]),
            "İKO İyimser": fmt_iko(s["İKO iyimser"]),
        } for k, s in enumerate(satir_t)])), unsafe_allow_html=True)
        en_etkili = satir_t[0]
        st.info(
            f"NBD'yi en çok etkileyen parametre **{en_etkili['Parametre']}** (salınım {para(en_etkili['NBD salınımı'])}). "
            f"Bantların hiçbirinde NBD negatife düşmüyorsa yatırım tek yönlü belirsizliklere karşı dayanıklıdır; "
            f"en düşük tek yönlü NBD: **{para(min(min(s['NBD kötümser'], s['NBD iyimser']) for s in satir_t))}**. "
            f"Bant genişlikleri parametrik varsayımdır."
        )

        st.divider()
        # --- MONTE CARLO ---
        st.markdown("### 🎲 Korelasyonlu Monte Carlo Simülasyonu")
        mc = aktif_mc()
        mco = mc_ozet(mc)
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Zarar Olasılığı P(NBD < 0)", f"%{mco['p_zarar'] * 100:.2f}")
        k2.metric("NBD P10", para(mco["nbd_p10"]))
        k3.metric("NBD P50 (medyan)", para(mco["nbd_p50"]))
        k4.metric("NBD P90", para(mco["nbd_p90"]))
        k5.metric("NBD ortalama ± std", f"{mco['nbd_ort']:,.0f} €", f"± {mco['nbd_std']:,.0f} €", delta_color="off")
        st.caption(
            f"N = {mc['n']:,} çekiliş, seed = {mc['seed']} (aynı ayarlarla sonuçlar birebir tekrarlanır). P5/P10/P50/P90/P95 burada "
            f"dağılımın 5., 10., 50., 90. ve 95. yüzdeliklerini ifade eder (P5 en kötümser, P95 en iyimser). Enerji verim raporlarındaki "
            f"aşılma olasılığı gösteriminde 10. yüzdelik 'P90' olarak anılır."
        )

        fig_h = go.Figure()
        fig_h.add_trace(go.Histogram(x=mc["nbd"], nbinsx=60, marker_color="#2E86C1", name="NBD"))
        for q, renk, ad in ((0.0, "red", "NBD = 0"), (mco["nbd_p5"], "darkorange", "P5"), (mco["nbd_p10"], "orange", "P10"),
                            (mco["nbd_p50"], "white", "P50"), (mco["nbd_p90"], "lightgreen", "P90"),
                            (mco["nbd_p95"], "green", "P95")):
            fig_h.add_vline(x=q, line_dash="dash", line_color=renk, annotation_text=ad)
        fig_h.update_layout(title="NBD Olasılık Dağılımı", xaxis_title="NBD (€)", yaxis_title="Çekiliş sayısı",
                            height=360, margin=dict(t=45, b=10, l=10, r=10), showlegend=False)
        st.plotly_chart(fig_h, **GENIS)

        c_a, c_b = st.columns(2)
        with c_a:
            st.markdown("**Yüzdelikler**")
            QS = (5, 10, 50, 90, 95)
            st.markdown(tablo_html(pd.DataFrame([
                {"Gösterge": "NBD (€)", **{f"P{q}": f"{mco[f'nbd_p{q}']:,.0f}" for q in QS}},
                {"Gösterge": "İKO", **{f"P{q}": f"%{mco[f'iko_p{q}'] * 100:.2f}" for q in QS}},
                {"Gösterge": "İskontolu geri ödeme (yıl)",
                 **{f"P{q}": fmt_gos(mco[f"gos_p{q}"] if mco[f"gos_p{q}"] <= PROJE_OMRU else None, 2) for q in QS}},
            ])), unsafe_allow_html=True)
            st.caption(f"Geri ödeme satırında P5 en kısa, P95 en uzun süreyi gösterir. 25 yılda geri dönmeyen çekiliş payı: "
                       f"%{mco['p_gos_25'] * 100:.2f}. Zarar olasılığının Monte Carlo standart hatası √(p(1−p)/N) = "
                       f"{mco['p_zarar_se'] * 100:.2f} puan.")
        with c_b:
            sp = mc["spearman"]
            fig_sp = go.Figure(go.Bar(x=sp.values[::-1], y=list(sp.index[::-1]), orientation="h",
                                      marker_color=["#27AE60" if v > 0 else "#C0392B" for v in sp.values[::-1]]))
            fig_sp.update_layout(title="NBD ile Sıra Korelasyonu (Spearman)", xaxis_title="ρ_s", height=330,
                                 margin=dict(t=45, b=10, l=10, r=10))
            st.plotly_chart(fig_sp, **GENIS)

        d = mc["dagilim"]
        st.markdown("**Dağılım varsayımları** (sol paneldeki 'Risk analizi ayarları' bölümünden değiştirilebilir)")
        st.markdown(tablo_html(pd.DataFrame([
            {"Girdi": "CAPEX çarpanı", "Dağılım": f"PERT (min {d['capex_min']:.2f}, en olası 1,00, maks {d['capex_max']:.2f})"},
            {"Girdi": "Özgül verim çarpanı", "Dağılım": f"Normal (1, σ = %{d['sigma_verim'] * 100:.2f}) — PVGIS-SARAH3 (2005–2023) iklim (%3,16) + PVsyst sistem (%1,80) RSS"},
            {"Girdi": "OPEX çarpanı", "Dağılım": f"Normal (1, σ = %{d['sigma_opex'] * 100:.0f})"},
            {"Girdi": "Alım süresi sonrası düşüş", "Dağılım": f"Üçgen (%{d['dusus_min'] * 100:.0f}, %{SURE_SONU_DUSUS * 100:.0f}, %{d['dusus_max'] * 100:.0f}) — EPİAŞ PTF 2016–2026 güneş yakalama fiyatı"},
            {"Girdi": "Öz tüketim değeri seviyesi", "Dağılım": f"Kırpılmış normal (1, σ_alış = %{d['sigma_alis'] * 100:.0f}; [0,30; 2,50]) — EPDK 2016–2026 + TCMB EVDS, 2022 hariç (stres %23)"},
            {"Girdi": "Satış bedeli seviyesi", "Dağılım": f"Kırpılmış normal (1, σ_satış = %{d['sigma_satis'] * 100:.0f}; [0,30; 2,50]) — EPDK 2016–2026 + TCMB EVDS, 2022 hariç (stres %32)"},
            {"Girdi": "Öz tüketim ↔ satış seviye korelasyonu", "Dağılım": f"ρ = {d['rho']:.2f} (Cholesky) — EPDK 2016–2026 yıllık seviye r = 0,92"},
            {"Girdi": "Öz tüketim ve satış tarifesi yıllık artışı", "Dağılım": f"Çok değişkenli normal (%{d['artis_ort'] * 100:.1f}, σ = {d['sigma_artis'] * 100:.1f} puan), ρ = {d['rho']:.2f}; seviye–artış korelasyonu 0"},
            {"Girdi": "Sermaye maliyeti ve PPA fiyatı", "Dağılım": "Sabit (karar parametresi / sözleşme koşulu)"},
        ])), unsafe_allow_html=True)
        st.caption(f"Gerçekleşen örneklem korelasyonu (tarife seviyeleri): {mc['gercek_rho']:.3f}; alt sınırda (0,30) "
                   f"kırpılan çekiliş oranı %{mc.get('kirpma_orani', 0.0) * 100:.2f}.")

        if mco["p_zarar"] < 0.05:
            st.success(
                f"**Risk Değerlendirmesi:** Tanımlanan belirsizlikler altında zarar olasılığı **%{mco['p_zarar'] * 100:.2f}** ile düşüktür. "
                f"NBD çekilişlerin %80'inde **{para(mco['nbd_p10'])}** ile **{para(mco['nbd_p90'])}** arasındadır. "
                f"Sonucu en çok belirleyen girdi **{mc['spearman'].index[0]}** olup tarife riskinin yönetimi (ör. uzun vadeli "
                f"tarife senaryoları, öz tüketim payının artırılması) önceliklidir."
            )
        else:
            st.warning(
                f"**Risk Değerlendirmesi:** Zarar olasılığı **%{mco['p_zarar'] * 100:.1f}**'dir. NBD'nin %80 aralığı "
                f"{para(mco['nbd_p10'])} – {para(mco['nbd_p90'])}. En etkili girdi: **{mc['spearman'].index[0]}**."
            )

        # --- PVGIS-SARAH3 IŞINIM ÇAPRAZ KONTROLÜ VE STRES TESTİ ---
        with st.expander("PVGIS-SARAH3 (2005–2023) Işınım Çapraz Kontrolü ve Stres Testi"):
            st.markdown(
                f"- **Gerçek ışınım serisi:** PVGIS-SARAH3, 39,920° K / 41,240° D, 2005–2023 (19 yıl, 228 aylık gözlem); 8° eğimli "
                f"yüzeyde yıllık ortalama H(i) = **{PVGIS_GLOBINC_ORT:,.2f} kWh/m²** (PVsyst VC2 Meteonorm 9.0 GlobInc: "
                f"{METEONORM_GLOBINC:,.1f} kWh/m²).\n"
                f"- **Yıllar arası iklim değişkenliği:** σ_iklim = **%{PVGIS_IKLIM_SIGMA * 100:.2f}** (yıllık H(i), n = 19, ddof = 1).\n"
                f"- **PVsyst VC2 sistem belirsizliği:** modül %1,00 · invertör %0,50 · kirlenme/uyumsuzluk %1,00 · degradasyon %1,00 "
                f"→ σ_sistem = **%{PVSYST_SISTEM_SIGMA * 100:.2f}**.\n"
                f"- **Birleşik özgül verim belirsizliği (RSS):** σ = √(σ_iklim² + σ_sistem²) = **%{SIGMA_VERIM_BAZ * 100:.2f}** "
                f"(Tornado P90/P10 bandı ve Monte Carlo varsayılanı)."
            )
            r_st = simulasyon_hesapla(**{**TABAN_KW, "verim_carpan": PVGIS_VERIM_ORANI, "detay": False})
            st.markdown(f"**Stres testi — özgül verim × {PVGIS_VERIM_ORANI:.4f} "
                        f"(PVGIS-SARAH3, Meteonorm 9.0'a göre −%{(1 - PVGIS_VERIM_ORANI) * 100:.2f} ışınım)**")
            p1, p2, p3, p4 = st.columns(4)
            p1.metric("NBD (stres)", para(r_st["nbd"]), f"{r_st['nbd'] - res['nbd']:+,.0f} € (baza göre)",
                      delta_color="normal" if r_st["nbd"] >= res["nbd"] else "inverse")
            p2.metric("İKO (stres)", fmt_iko(r_st["ivo"]),
                      f"{(r_st['ivo'] - res['ivo']) * 100:+.2f} puan" if (r_st["ivo"] is not None and res["ivo"] is not None) else None)
            p3.metric("İskontolu Geri Ödeme (stres)", fmt_gos(r_st["gos_isk"], 2),
                      f"Baz: {fmt_gos(res['gos_isk'], 2)}", delta_color="off")
            p4.metric("LCOE (stres)", f"{r_st['lcoe']:.4f} €/kWh", f"Baz: {res['lcoe']:.4f} €/kWh", delta_color="off")
            karar_st = "pozitif kalmaktadır" if r_st["nbd"] > 0 else "negatife dönmektedir"
            st.caption(
                f"Aktif bina seçimi, iş modeli, BESS ve invertör ayarlarıyla anlık hesaplanır. Üretim, iki uydu veri tabanının 8° eğimli "
                f"yüzey yıllık ışınım oranıyla doğrusal ölçeklenmiştir; düşük ışınımdaki küçük ısıl kazanç yok sayıldığından ihtiyatlı "
                f"bir alt sınırdır. Bu fark altında NBD {karar_st} (SM = %{res['iskonto_eff'] * 100:.2f})."
            )

# ==============================================================================
# BÜTÇE KISITLI AŞAMALANDIRMA
# ==============================================================================
elif gorunum == "Bütçe Kısıtlı Aşamalandırma":
    st.header("Bütçe Kısıtlı Aşamalandırma ve Bina Önceliklendirme")
    st.markdown(
        "Bu sayfa sol paneldeki bina seçiminden bağımsız olarak **11 uygun binanın tamamı** üzerinde çalışır; iş modeli, "
        "sermaye maliyeti ve invertör yenileme varsayımları sol panelden alınır (BESS hariç)."
    )
    st.caption(model_ozeti_satiri())
    sh = shapley_onbellek(*KOAL_ANAHTAR)
    shapley_kwp = [sh["shapley"][i] / UYGUN_KWP[i] for i in range(len(UYGUN_BINALAR))]

    # --- AHP-TOPSIS ---
    st.markdown("### 🏗️ Bina Önceliklendirme (AHP ağırlıkları + TOPSIS)")
    st.markdown(
        f"Varsayılan ağırlıklar, aşağıdaki ikili karşılaştırma matrisinden temel özvektör yöntemiyle türetilmiştir "
        f"(λ_maks = {AHP_LAMBDA:.4f}, tutarlılık oranı CR = **{AHP_CR:.4f}** < 0,10). Karar verici ağırlıkları kaydırıcılarla "
        f"değiştirebilir; toplam otomatik olarak %100'e normalize edilir."
    )
    with st.expander("AHP ikili karşılaştırma matrisi"):
        st.markdown(tablo_html(pd.DataFrame(np.round(AHP_KARSILASTIRMA, 3), columns=KRITERLER).assign(
            **{"Kriter": KRITERLER, "AHP ağırlığı": [f"%{w * 100:.1f}" for w in AHP_W]})[["Kriter"] + KRITERLER + ["AHP ağırlığı"]]),
            unsafe_allow_html=True)
    wc = st.columns(4)
    # Varsayılanlar AHP özvektör ağırlıklarının kendisidir (%0,01 hassasiyet); tamsayıya yuvarlanmaz.
    ham_w = [wc[j].slider(KRITERLER[j], 0.0, 100.0, float(round(AHP_W[j] * 100, 2)), 0.01, format="%.2f", key=f"w_{j}")
             for j in range(4)]
    if sum(ham_w) == 0:
        ham_w = [1, 1, 1, 1]
    agirlik = np.array(ham_w, dtype=float) / sum(ham_w)
    st.caption("Normalize ağırlıklar: " + " · ".join(f"{KRITERLER[j]} %{agirlik[j] * 100:.1f}" for j in range(4)))

    st.markdown(
        "**Nitel kriter puanları (1 = zayıf … 5 = çok iyi)** — çatı notlarına dayalı *uzman değerlendirmesiyle güncellenebilir "
        "başlangıç skorlarıdır*; tablodaki hücreler düzenlenebilir. Ekonomik katkı sütunu modelden hesaplanır."
    )
    nitel_df = pd.DataFrame({
        "Bina": UYGUN_BINALAR,
        KRITERLER[0]: np.round(shapley_kwp, 1),
        KRITERLER[1]: [NITEL_BASLANGIC[b][0] for b in UYGUN_BINALAR],
        KRITERLER[2]: [NITEL_BASLANGIC[b][1] for b in UYGUN_BINALAR],
        KRITERLER[3]: [NITEL_BASLANGIC[b][2] for b in UYGUN_BINALAR],
    })
    try:
        nitel_ed = st.data_editor(
            nitel_df, hide_index=True, disabled=["Bina", KRITERLER[0]], key="nitel_puanlar",
            column_config={k: st.column_config.NumberColumn(k, min_value=1, max_value=5, step=1) for k in KRITERLER[1:]},
            **GENIS
        )
    except ImportError:
        # st.data_editor pyarrow gerektirir; pyarrow yüklenemeyen ortamlarda (ör. NumPy sürüm uyumsuzluğu)
        # aynı puanlar sayı alanlarıyla düzenlenir. Yalnızca ImportError yakalanır; diğer hatalar gizlenmez.
        st.warning(
            "Etkileşimli tablo bu ortamda açılamadı (pyarrow yüklenemedi). Puanlar aşağıdaki alanlardan düzenlenebilir; "
            "hesaplama aynıdır."
        )
        nitel_ed = nitel_df.copy()
        with st.expander("Nitel kriter puanlarını düzenle", expanded=True):
            oranlar = [3, 2, 2, 2]
            baslik = st.columns(oranlar)
            baslik[0].markdown("**Bina**")
            for j in range(1, 4):
                baslik[j].markdown(f"**{KRITERLER[j]}**")
            for i, b in enumerate(UYGUN_BINALAR):
                sutun = st.columns(oranlar)
                sutun[0].markdown(f"{b}  \n<small>Ekonomik katkı: {nitel_df.loc[i, KRITERLER[0]]:,.1f} €/kWp</small>",
                                  unsafe_allow_html=True)
                for j in range(1, 4):
                    nitel_ed.loc[i, KRITERLER[j]] = sutun[j].number_input(
                        KRITERLER[j], min_value=1, max_value=5, value=int(nitel_df.loc[i, KRITERLER[j]]), step=1,
                        key=f"nitel_{i}_{j}", label_visibility="collapsed"
                    )
        st.markdown(tablo_html(nitel_ed), unsafe_allow_html=True)
    X = nitel_ed[KRITERLER].to_numpy(dtype=float)
    if X[:, 0].min() <= 0:
        st.caption("Ekonomik katkı sütununda sıfır veya negatif Shapley €/kWp değeri var; TOPSIS vektör normalizasyonu "
                   "öncesinde bu sütun doğrusal öteleme ile pozitifleştirilmiştir (sıralama korunur).")
    C = topsis(X, agirlik)  # pozitif_otele() koruması topsis() içindedir
    top_df = pd.DataFrame({"Bina": UYGUN_BINALAR, "TOPSIS yakınlık katsayısı (C)": C, "kWp": UYGUN_KWP,
                           "Shapley (€)": sh["shapley"]}).sort_values("TOPSIS yakınlık katsayısı (C)", ascending=False)
    top_df.insert(0, "Sıra", range(1, len(top_df) + 1))
    tc1, tc2 = st.columns([3, 2])
    with tc1:
        st.markdown(tablo_html(top_df.assign(**{
            "TOPSIS yakınlık katsayısı (C)": top_df["TOPSIS yakınlık katsayısı (C)"].map(lambda v: f"{v:.4f}"),
            "kWp": top_df["kWp"].map(lambda v: f"{v:.2f}"), "Shapley (€)": top_df["Shapley (€)"].map(lambda v: f"{v:,.0f}")})),
            unsafe_allow_html=True)
    with tc2:
        fig_tp = go.Figure(go.Bar(x=top_df["TOPSIS yakınlık katsayısı (C)"][::-1], y=top_df["Bina"][::-1], orientation="h",
                                  marker_color="#8E44AD"))
        fig_tp.update_layout(title="TOPSIS Sıralaması", xaxis_title="C (0–1)", height=380, margin=dict(t=45, b=10, l=10, r=10))
        st.plotly_chart(fig_tp, **GENIS)

    st.divider()
    # --- 0-1 SERMAYE TAYINLAMASI ---
    st.markdown("### 💶 1. Faz Bütçe Optimizasyonu (0-1 Sermaye Tayınlaması)")
    amac_secim = st.radio(
        "Amaç fonksiyonu:",
        ("NBD'yi en büyükle", "Bileşik skor: ω·NBD + (1 − ω)·TOPSIS ağırlıklı kapasite"), horizontal=True
    )
    amac = "nbd" if amac_secim.startswith("NBD") else "bilesik"
    lam = st.slider("ω (NBD ağırlığı)", 0.0, 1.0, 0.7, 0.05, disabled=(amac == "nbd"))
    st.markdown(
        f"Kısıt: CAPEX(S) ≤ **{para(faz1_butce)}** (sol panel, 'Aşamalandırma ayarları'). Sabit proje maliyetleri ve invertör "
        f"seçimi her bina kümesi için yeniden kurulduğundan maliyet toplamsal değildir; bu nedenle 2.047 kümenin tamamı taranarak "
        f"kesin optimum bulunur."
    )
    koal, faz = faz_onerisi(faz1_butce, amac=amac, topsis_c=C, lam=lam)
    _, faz_nbd = faz_onerisi(faz1_butce, amac="nbd")
    if faz is None:
        st.error("Seçilen bütçe hiçbir binanın tek başına kurulumuna yetmemektedir.")
    else:
        f1_bina = maske_binalar(faz["maske"], UYGUN_BINALAR)
        f2_bina = [b for b in UYGUN_BINALAR if b not in f1_bina]
        r_f1 = simulasyon_hesapla(faz["kwp"], sum(tum_binalar[b]["panel"] for b in f1_bina), bess_kwh=0.0, **ORTAK)
        v_tam = float(koal["nbd"][(1 << len(UYGUN_BINALAR)) - 1])
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("1. Faz CAPEX", para(faz["capex"]), f"Bütçe kullanımı %{faz['capex'] / faz1_butce * 100:.1f}", delta_color="off")
        m2.metric("1. Faz NBD", para(faz["nbd"]))
        m3.metric("1. Faz İKO", fmt_iko(r_f1["ivo"]))
        m4.metric("1. Faz Kurulu Güç", f"{faz['kwp']:,.1f} kWp", f"{len(f1_bina)} bina", delta_color="off")
        m5.metric("Tam Kampüs NBD", para(v_tam), f"1. Faz payı %{faz['nbd'] / v_tam * 100:.1f}" if v_tam else None, delta_color="off")
        fc1, fc2 = st.columns(2)
        fc1.success("**1. Faz binaları:** " + ", ".join(f1_bina))
        fc2.info("**2. Faz binaları:** " + (", ".join(f2_bina) if f2_bina else "—"))
        st.caption(
            f"2. Fazın tam kampüse tamamlanmasıyla eklenecek NBD (eşzamanlı kurulum varsayımıyla): "
            f"{para(v_tam - faz['nbd'])}. 2. Faz ertelenirse ek sabit maliyetler ve zamanlama farkı bu değeri değiştirir."
        )
        if amac == "bilesik" and faz_nbd is not None:
            st.markdown(tablo_html(pd.DataFrame([
                {"Amaç": "Yalnızca NBD", "1. Faz binaları": ", ".join(maske_binalar(faz_nbd["maske"], UYGUN_BINALAR)),
                 "CAPEX (€)": f"{faz_nbd['capex']:,.0f}", "NBD (€)": f"{faz_nbd['nbd']:,.0f}"},
                {"Amaç": f"Bileşik (ω = {lam:.2f})", "1. Faz binaları": ", ".join(f1_bina),
                 "CAPEX (€)": f"{faz['capex']:,.0f}", "NBD (€)": f"{faz['nbd']:,.0f}"},
                {"Amaç": "Mühendislik önceliklerinin NBD maliyeti", "1. Faz binaları": "",
                 "CAPEX (€)": "", "NBD (€)": f"{faz['nbd'] - faz_nbd['nbd']:+,.0f}"},
            ])), unsafe_allow_html=True)

        ex, ey, _ = etkin_sinir(koal)
        fig_es = go.Figure()
        fig_es.add_trace(go.Scatter(x=koal["capex"][1:] / 1000.0, y=koal["nbd"][1:] / 1000.0, mode="markers",
                                    marker=dict(size=4, color="rgba(160,160,160,0.45)"), name="Tüm bina kümeleri (2.047)"))
        fig_es.add_trace(go.Scatter(x=np.array(ex) / 1000.0, y=np.array(ey) / 1000.0, mode="lines",
                                    line=dict(color="#F39C12", width=3), name="Etkin sınır"))
        fig_es.add_trace(go.Scatter(x=[faz["capex"] / 1000.0], y=[faz["nbd"] / 1000.0], mode="markers",
                                    marker=dict(size=16, color="#E74C3C", symbol="star"), name="Seçilen 1. Faz"))
        fig_es.add_vline(x=faz1_butce / 1000.0, line_dash="dash", line_color="red", annotation_text="Bütçe")
        fig_es.update_layout(title="Bütçe – NBD Etkin Sınırı", xaxis_title="CAPEX (k€)", yaxis_title="NBD (k€)",
                             height=420, margin=dict(t=45, b=10, l=10, r=10), legend=dict(orientation="h"))
        st.plotly_chart(fig_es, **GENIS)
        st.caption(
            "Etkin sınır, her bütçe düzeyinde ulaşılabilecek en yüksek NBD'yi gösterir. Binaların Shapley €/kWp değerleri birbirine "
            "yakın olduğundan NBD odaklı çözüm bütçeyi en fazla dolduran kümeye yönelir; bileşik skor, mühendislik önceliklerini "
            "(statik, erişim, gölgelenme) ekonomik katkıyla birlikte yansıtır."
        )

        yo = yakin_optimum_kumeler(koal, faz1_butce, tolerans=0.01)
        if yo is not None:
            with st.expander(f"Optimuma %1 yakın alternatif kümeler: {yo['sayi']} küme"):
                st.markdown(
                    f"Bütçe altında NBD'si en iyi kümenin en fazla %1 altında kalan **{yo['sayi']}** bina kümesi vardır "
                    f"(eşik {para(yo['esik'])}). Tek ortalama düzlem (8°, −7,6°) ve doygunluk eğrisi yaklaşıklıkları binalar "
                    f"arasındaki farkları bu düzeyde örtebileceğinden, bu kümeler arasındaki seçim statik tahkik, erişim ve "
                    f"saha önceliklerine göre yapılmalıdır. Binaların bu kümelerde yer alma sıklığı:")
                st.markdown(tablo_html(pd.DataFrame(
                    [{"Bina": b, "Yer aldığı küme sayısı": n, "Pay (%)": f"{n / yo['sayi'] * 100:.0f}"}
                     for b, n in sorted(yo["bina_sikligi"].items(), key=lambda kv: -kv[1])])), unsafe_allow_html=True)
                df_yo = yo["liste"].head(15).copy()
                df_yo["CAPEX (€)"] = df_yo["CAPEX (€)"].map(lambda v: f"{v:,.0f}")
                df_yo["NBD (€)"] = df_yo["NBD (€)"].map(lambda v: f"{v:,.0f}")
                df_yo["Optimuma göre fark (%)"] = df_yo["Optimuma göre fark (%)"].map(lambda v: f"{v:.2f}")
                st.markdown(tablo_html(df_yo), unsafe_allow_html=True)

# ==============================================================================
# MODEL DOĞRULAMA (PVsyst VC2 MUTABAKATI)
# ==============================================================================
elif gorunum == "Model Doğrulama (PVsyst VC2 Mutabakatı)":
    st.header("Model Doğrulama: PVsyst VC2 Mutabakatı")
    st.markdown(
        "Karar destek modeli, PVsyst VC2 raporunun girdileriyle (tam kampüs, 11 bina, BESS yok, kamu modeli, %7,50 iskonto, "
        "VC2 invertör yenileme girdisi, VC2'nin 11. yıldan itibaren uyguladığı satış bedeline karşılık gelen %37 alım süresi "
        "sonrası düşüş) çalıştırıldığında raporun finansal sonuçlarını yeniden üretir. Ampirik kalibrasyondaki %45 düşüş "
        "(EPİAŞ PTF güneş yakalama fiyatı) yalnızca gerçekçi modda ve risk analizinde kullanılır; mutabakat bu nedenle "
        "kalibrasyondan etkilenmez. Aşağıdaki karşılaştırma sol paneldeki seçimlerden bağımsızdır."
    )
    taban = dict(kwp=CAP_FULL, panels=PANEL_FULL, bess_kwh=0.0, iskonto=0.075, vergi_orani=0.0, is_modeli="kamu")
    r_mut = simulasyon_hesapla(inv_yenileme_modu="pvsyst", **taban)
    r_gb = simulasyon_hesapla(inv_yenileme_modu="gercek", **taban)
    pv = PVSYST_VC2_OZET

    def m_deg(r):
        return {
            "CAPEX (€)": r["capex_toplam"], "1. Yıl OPEX (€)": r["opex_y1"],
            "Ortalama OPEX, enflasyonsuz (€/yıl)": r["opex_y1"] + (r["capex_inv_ekipman"] / 12.0 * 2 / 25.0 if r["inv_yenileme_modu"] == "pvsyst" else 0.0),
            "Ortalama OPEX, enflasyonlu (€/yıl)": r["ort_opex_enf"],
            "NBD (€)": r["nbd"], "İKO (%)": r["ivo"] * 100.0, "Geri Ödeme Süresi (yıl)": r["gos_isk"],
            "Yatırımın Geri Dönüşü (%)": r["roi"], "Yıllık Üretim (kWh)": r["uretim_y1"],
            "Öz Tüketim E_Solar (kWh)": r["esolar_y1"], "Şebekeye Satış E_Grid (kWh)": r["egrid_y1"],
            "LCOE (€/kWh)": r["lcoe"],
        }
    mm, gg = m_deg(r_mut), m_deg(r_gb)
    satirlar_m = []
    for anahtar, pv_deger in pv.items():
        hassas = 4 if "LCOE" in anahtar else 2
        satirlar_m.append({
            "Gösterge": anahtar, "PVsyst VC2 Raporu": f"{pv_deger:,.{hassas}f}",
            "KDS — Mutabakat Modu": f"{mm[anahtar]:,.{hassas}f}", "Fark (Mutabakat − VC2)": f"{mm[anahtar] - pv_deger:+,.{hassas}f}",
            "KDS — Gerçekçi Baz": f"{gg[anahtar]:,.{hassas}f}", "Fark (Gerçekçi − VC2)": f"{gg[anahtar] - pv_deger:+,.{hassas}f}",
        })
    st.markdown("#### Özet Göstergeler")
    st.markdown(tablo_html(pd.DataFrame(satirlar_m)), unsafe_allow_html=True)
    st.caption(
        "Raporda yuvarlanmış yayımlanan değerler (İKO, geri ödeme, LCOE) yuvarlama düzeyinde karşılaştırılmalıdır. "
        "PVsyst LCOE değeri (0,0579 €/kWh) farklı bir tanımla hesaplanmaktadır; KDS LCOE'si iskontolu toplam maliyetin "
        "iskontolu toplam üretime oranıdır."
    )

    st.markdown("#### Yıllık Nakit Akışı Mutabakatı (Mutabakat Modu)")
    tb = r_mut["tablo"]
    yil_sat = []
    maks_fark = 0.0
    for yil, (p_satis, p_opex, p_tas, p_bir) in PVSYST_VC2_YILLIK.items():
        row = tb.iloc[yil]
        farklar = [row["Elektrik Satışı"] - p_satis, row["İşletme Gideri"] - p_opex,
                   row["Öz Tüketim Tasarrufu"] - p_tas, row["Birikmiş İskontolu Kâr"] - p_bir]
        maks_fark = max(maks_fark, max(abs(f) for f in farklar))
        yil_sat.append({
            "Yıl": yil, "Satış — VC2": f"{p_satis:,}", "Satış — KDS": f"{row['Elektrik Satışı']:,.0f}",
            "OPEX — VC2": f"{p_opex:,}", "OPEX — KDS": f"{row['İşletme Gideri']:,.0f}",
            "Tasarruf — VC2": f"{p_tas:,}", "Tasarruf — KDS": f"{row['Öz Tüketim Tasarrufu']:,.0f}",
            "Birikmiş Kâr — VC2": f"{p_bir:,}", "Birikmiş Kâr — KDS": f"{row['Birikmiş İskontolu Kâr']:,.0f}",
        })
    st.markdown(tablo_html(pd.DataFrame(yil_sat)), unsafe_allow_html=True)
    st.success(f"25 yıl × 4 kalemde en büyük mutlak fark: **{maks_fark:,.2f} €** (VC2 tablosu tam sayıya yuvarlanmıştır).")

    st.markdown("#### Gerçekçi Baz Senaryonun VC2'den Farkı")
    st.markdown(
        f"- VC2 girdisinde invertör yenilemesi 12. ve 25. yılda **{r_mut['capex_inv_ekipman'] / 12.0:,.2f} €** (ekipman bedeli / 12) "
        f"olarak tanımlanmıştır; 25 yılda toplam **{r_mut['capex_inv_ekipman'] / 6.0:,.0f} €** (enflasyonsuz) yenileme harcaması öngörülür.\n"
        f"- Gerçekçi baz senaryoda 12. yılda ekipman ve kurulum bedeli (**{r_gb['capex_inv_ekipman'] + r_gb['capex_inv_kurulum']:,.0f} €**, "
        f"enflasyonla {r_gb['toplam_yenileme']:,.0f} €) yeniden yatırım olarak harcanır; 25. yılda yenileme yapılmaz.\n"
        f"- Sonuç: NBD **{r_mut['nbd']:,.0f} € → {r_gb['nbd']:,.0f} €** ({r_gb['nbd'] - r_mut['nbd']:+,.0f} €), "
        f"İKO **{fmt_iko(r_mut['ivo'])} → {fmt_iko(r_gb['ivo'])}**, LCOE **{r_mut['lcoe']:.4f} → {r_gb['lcoe']:.4f} €/kWh**."
    )

# ==============================================================================
# 4. PVSYST: SİSTEM ÖZETİ
# ==============================================================================
elif gorunum == "PVsyst: Sistem Özeti":
    st.header("PVsyst Raporu: Sistem ve Meteoroloji Özeti (V8.1.8 — VC2)")
    if res is None:
        st.warning("Lütfen sol menüden en az bir uygun bina seçin.")
    else:
        st.success(f"Aktif senaryo: {len(gecerli_bina_isimleri)} bina | Toplam {gecerli_kapasite:,.2f} kWp kurulu güç")
        st.markdown("### Coğrafi Konum, Proje Ayarları ve Ufuk")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Enlem", "39.9198 °K")
        c2.metric("Boylam", "41.2401 °D")
        c3.metric("Rakım", "1810 m")
        c4.metric("Saat Dilimi", "UTC+3")
        st.info("**Meteoroloji verisi:** Meteonorm 9.0, %100 uydu destekli sentetik saatlik seri (Erzurum Dadaşköy).")
        st.markdown("**Ufuk:** PVGIS API. Ortalama yükseklik 2,5°, albedo faktörü 0,79, difüz faktör 0,99.")

        st.markdown("### Kolektör Alanı ve Sistem Özeti")
        s1, s2, s3, s4, s5 = st.columns(5)
        s1.metric("Toplam Nominal Güç", f"{gecerli_kapasite:,.2f} kWp")
        s2.metric("Panel Sayısı", f"{toplam_panel:,} adet")
        s3.metric("İnvertör", f"{inv_sayisi} adet", res["inv_dagilim"])
        s4.metric("Performans Oranı (PR)", "%84,68")
        s5.metric("Özgül Üretim", f"{OZGUL_VERIM:,.0f} kWh/kWp/yıl")

        st.markdown("### Aylık Bilanço (PVsyst VC2, seçili kapasiteye ölçeklenmiş)")
        esolar_oran = res["esolar_y1"] / ESOLAR_FULL
        egrid_oran = res["egrid_y1"] / EGRID_FULL
        ay_esolar = [82.945, 85.642, 108.783, 107.012, 125.018, 122.076, 127.576, 130.766, 107.664, 106.718, 90.132, 66.292, 1260.624]
        ay_egrid = [69.662, 111.692, 206.846, 228.701, 264.300, 315.245, 320.956, 288.086, 247.368, 159.459, 83.568, 61.479, 2357.363]
        bilanco = {
            "Ay": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara", "Yıl"],
            "GlobHor (kWh/m²)": [70.3, 91.8, 147.7, 164.5, 198.8, 229.5, 236.7, 213.9, 170.4, 120.4, 75.9, 58.4, 1778.2],
            "T_Amb (°C)": [-10.44, -8.04, -0.45, 5.65, 10.55, 15.05, 19.25, 19.75, 14.65, 8.25, 0.25, -7.24, 5.68],
            "GlobInc (kWh/m²)": [84.9, 107.3, 163.7, 173.1, 202.5, 230.5, 239.6, 222.4, 185.4, 136.8, 90.9, 71.9, 1908.8],
            "E_Solar (öz tüketim, MWh)": [round(x * esolar_oran, 1) for x in ay_esolar],
            "E_Grid (şebekeye, MWh)": [round(x * egrid_oran, 1) for x in ay_egrid],
        }
        st.markdown(tablo_html(pd.DataFrame(bilanco)), unsafe_allow_html=True)

        st.markdown("### Optik Faktörler (Transpozisyon, IAM, Gölgeleme)")
        optik = {
            "Ay": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara", "Yıl"],
            "FTransp": [1.208, 1.169, 1.108, 1.052, 1.018, 1.004, 1.012, 1.040, 1.088, 1.137, 1.198, 1.232, 1.073],
            "FIAMShd": [0.818, 0.840, 0.913, 0.951, 0.965, 0.967, 0.968, 0.968, 0.963, 0.939, 0.892, 0.818, 0.935]
        }
        st.markdown(tablo_html(pd.DataFrame(optik)), unsafe_allow_html=True)

        st.markdown("### Sistem Kayıpları, Diyagramlar ve Tek Hat Şeması")
        col_img1, col_img2 = st.columns(2)
        with col_img1:
            if os.path.exists("kayiplar.png"):
                st.image("kayiplar.png", caption="Kayıplar diyagramı", **GENIS)
            if os.path.exists("cikis.png"):
                st.image("cikis.png", caption="Günlük çıkış dağılımı", **GENIS)
        with col_img2:
            if os.path.exists("izo.png"):
                st.image("izo.png", caption="İzo gölgeleme diyagramı", **GENIS)
            if os.path.exists("tekhat.png"):
                st.image("tekhat.png", caption="Tek hat şeması", **GENIS)
        st.info(
            "**Teknik performans:** Erzurum'un 1.810 m rakımı ve düşük yıllık ortalama ortam sıcaklığı (5,68 °C), modüllerdeki "
            "ısıl kayıpları sınırlandırarak %84,68 Performans Oranı ve 1.616 kWh/kWp/yıl özgül üretim sağlamaktadır."
        )

# ==============================================================================
# 5. PVSYST: FİNANSAL RAPOR
# ==============================================================================
elif gorunum == "PVsyst: Finansal Rapor":
    st.header("PVsyst Raporu: Finansal Analiz (V8.1.8 — VC2)")
    if res is None:
        st.warning("Lütfen sol menüden en az bir uygun bina seçin.")
    else:
        st.caption(model_ozeti_satiri())
        st.markdown("### Kurulum Maliyetleri (CAPEX)")
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            st.markdown(f"- **PV modül (120 €/adet):** {res['capex_modul']:,.2f} € ({toplam_panel:,} adet)")
            st.markdown(f"- **Panel sehpaları (41,50 €/adet):** {res['capex_sehpa']:,.2f} €")
            st.markdown(f"- **İnvertör ({res['inv_dagilim']}):** {res['capex_inv_ekipman']:,.2f} €")
            st.markdown(f"- **Diğer parçalar ve BOS (donatı, kablo, izleme):** {res['capex_bos_deg'] + res['capex_izleme_olcum']:,.2f} €")
        with col_c2:
            st.markdown(f"- **Kurulum, sevkiyat ve ayarlar:** {res['capex_modul_kurulum'] + res['capex_inv_kurulum'] + res['capex_sevkiyat_ayar']:,.2f} €")
            st.markdown(f"- **Şebeke bağlantısı:** {res['capex_sebeke']:,.2f} €")
            st.markdown(f"- **Çatı hazırlığı / iskele / statik düzenleme:** {res['capex_cati_haz']:,.2f} € "
                        f"(VC2 raporunda 'Arazi hazırlığı' kalemi)")
            st.markdown(f"- **Etüt, analiz ve kurulum sigortası:** {res['capex_etut'] + res['capex_sigorta_kur']:,.2f} €")
            if bess_kapasite > 0:
                st.markdown(f"- **Batarya depolama ({bess_kapasite:,} kWh):** {res['capex_bess']:,.2f} €")
            st.success(f"**TOPLAM CAPEX:** {res['capex_toplam']:,.2f} € (özgül yatırım {res['ozgul_capex']:.2f} €/Wp)")

        dusus_etkin = res["sure_sonu_dusus"]
        yil11 = TARIFE_SATIS_Y1 * ((1 + ENFLASYON) ** (ALIM_SURESI - 1)) * (1 - dusus_etkin)
        st.markdown("### İşletme Maliyetleri ve Tarife Varsayımları")
        col_o1, col_o2 = st.columns(2)
        with col_o1:
            st.markdown(f"- **1. yıl OPEX (bakım, izleme, temizlik, sigorta, idari):** {res['opex_y1']:,.2f} €/yıl")
            st.markdown(f"- **25 yıl enflasyonlu ortalama OPEX:** {res['ort_opex_enf']:,.2f} €/yıl")
            st.markdown(f"- **25 yılda yenileme yatırımı:** {res['toplam_yenileme']:,.2f} €")
            st.markdown(f"- **İnvertör yenileme modeli:** {inv_mod_secim}")
        with col_o2:
            st.markdown(f"- **İhtiyaç fazlası satış bedeli (ilk {ALIM_SURESI} yıl, lisanssız üretim mevzuatı):** "
                        f"{TARIFE_SATIS_Y1:.5f} €/kWh, yıllık +%{ENFLASYON * 100:.0f}")
            st.markdown(f"- **Alım süresi sonrası:** %{dusus_etkin * 100:.0f} düşüş"
                        + (" (PVsyst VC2 girdisi, mutabakat modu)" if inv_mod_kod == "pvsyst" else " (EPİAŞ PTF güneş yakalama fiyatı)")
                        + f"; 11. yıl ≈ {yil11:.4f} €/kWh, sonrasında nominal sabit (yalnızca bozunum)")
            st.markdown(f"- **Öz tüketim birim değeri:** {TARIFE_OZTUK_Y1:.5f} €/kWh, yıllık +%{ENFLASYON * 100:.0f}")
            st.markdown(f"- **Sermaye maliyeti:** %{iskonto_yuzde:.2f} | **Vergi:** %{vergi_yuzde} | **Amortisman:** 10 yıl ({amort_secim})")

        st.divider()
        st.markdown("### 📈 25 Yıllık Ekonomik Sonuçlar (€)")
        kolonlar = ["Yıl", "Elektrik Satışı", "Öz Kaynak", "İşletme Gideri", "Yenileme Yatırımı", "Amortisman Payı",
                    "Vergiye Tabi Gelir", "Vergiler", "Net Kâr", "Öz Tüketim Tasarrufu", "Birikmiş İskontolu Kâr", "% İtfa"]
        if is_modeli == "esco":
            kolonlar.insert(2, "PPA Geliri")
        df_fin = res["tablo"][kolonlar].copy()
        for col in df_fin.columns:
            if col == "Yıl":
                df_fin[col] = df_fin[col].astype(int).astype(str)
            elif col == "% İtfa":
                df_fin[col] = df_fin[col].apply(lambda x: f"% {x:.1f}")
            else:
                df_fin[col] = df_fin[col].apply(lambda x: f"{x:,.0f}")
        st.markdown(tablo_html(df_fin), unsafe_allow_html=True)
        st.caption("Net Kâr = satış geliri − işletme gideri − vergi (PVsyst tanımı; öz tüketim tasarrufu ayrı sütundadır). "
                   "Kamu modelinde vergiye tabi gelir oluşmaz.")

# ==============================================================================
# 6. PVSYST: KARBON BİLANÇOSU
# ==============================================================================
elif gorunum == "PVsyst: Karbon Bilançosu":
    st.header("PVsyst Raporu: CO₂ Emisyon Bilançosu (V8.1.8 — VC2)")
    if res is None:
        st.warning("Lütfen sol menüden en az bir uygun bina seçin.")
    else:
        kb = karbon_bilancosu(res, bess_kapasite)
        st.markdown(
            f"Sistem ömrü (25 yıl) boyunca karbon bilançosu, yıllık %{BOZUNUM * 100:.1f} modül bozunumu dahil. İki resmî "
            f"ETKB-EVÇED 2024 emisyon faktörü kullanılır (hesaplama yayımı 10.12.2026): **kaçınılan emisyon, CPBT ve Sosyal NBD** "
            f"için güneş-rüzgâr birleşik marjı **{EMISYON_BIRLESIK_MARJ:.4f} tCO₂/MWh** (ETKB-EVÇED-FRM-039, tüm üretim); "
            f"**Kapsam 2 envanter azaltımı** için dağıtım hattı tüketim noktası faktörü **{EMISYON_KAPSAM2:.3f} tCO₂-eşd./MWh** "
            f"(ETKB-EVÇED-FRM-042, yalnızca öz tüketim)."
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Brüt Kaçınılan Emisyon (bozunumlu)", f"{kb['brut_onlenen']:,.1f} tCO₂")
        c2.metric("Sistem Gömülü Karbonu (LCE)", f"{kb['toplam_lce']:,.1f} tCO₂")
        c3.metric("Net Önlenen CO₂ = Brüt − LCE", f"{kb['net_onlenen']:,.1f} tCO₂")
        c4.metric("Karbon Geri Ödeme Süresi", f"{kb['cpbt']:.2f} yıl")

        st.markdown("#### Kapsam 2 Azaltımı ve Kaçınılan Şebeke Emisyonu")
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("Kapsam 2 azaltımı (öz tüketim, 25 yıl)", f"{kb['kapsam2_azaltim']:,.1f} tCO₂-eşd.",
                  f"EF {EMISYON_KAPSAM2:.3f}; 1. yıl {kb['yillik_kapsam2'][0]:,.1f} t", delta_color="off")
        e2.metric("Kaçınılan şebeke emisyonu (veriş, 25 yıl)", f"{kb['veris_onlenen']:,.1f} tCO₂",
                  f"brüt kaçınılanın %{kb['veris_pay'] * 100:.1f}'i (EF {EMISYON_BIRLESIK_MARJ:.4f})", delta_color="off")
        e3.metric(f"Öğrenci başına net azaltım ({kb['ogrenci']:,} öğrenci)", f"{kb['ogr_kg_yil_net_ort']:,.1f} kgCO₂/öğr.·yıl",
                  f"25 yılda {kb['ogr_t_25_net']:,.2f} tCO₂/öğrenci", delta_color="off")
        e4.metric("Öğrenci başına Kapsam 2 azaltımı (1. yıl)", f"{kb['ogr_kg_yil_kapsam2_y1']:,.1f} kgCO₂/öğr.·yıl",
                  f"1. yıl brüt: {kb['ogr_kg_yil_brut_y1']:,.1f} kgCO₂/öğr.", delta_color="off")
        st.caption(
            "Kurumun Kapsam 2 envanterini yalnızca öz tüketilen enerji azaltır (GHG Protokolü, konum bazlı yaklaşım; tüketim "
            "noktası faktörü). Proje bazlı kaçınılan emisyon, tesisin yerini aldığı marjinal şebeke üretimini yansıtan birleşik marj "
            "faktörüyle şebekeye teslim edilen tüm enerji (öz tüketim + veriş) üzerinden hesaplanır ve kurum envanterinden ayrıca "
            "düşülmez; BESS seçildiğinde batarya kaybı böylece düşülür. Net azaltım (brüt − LCE) 25 yıla bölünerek öğrenci başına "
            "yıllık ortalamaya çevrilir. LCE (PVsyst) CO₂-eşdeğerdir; birleşik marj faktörü yalnız CO₂ olarak yayımlanmıştır "
            "(tüketim noktası faktöründe iki birim arasındaki fark %0,7)."
        )

        yillar_co2 = list(range(0, 26))
        co2 = [-kb["toplam_lce"]]
        for y in kb["yillik_onlenen"]:
            co2.append(co2[-1] + y)
        fig_co2 = go.Figure()
        fig_co2.add_trace(go.Scatter(x=yillar_co2, y=co2, mode="lines+markers", name="Net CO₂ bilançosu",
                                     line=dict(color="forestgreen", width=3)))
        fig_co2.add_hline(y=0, line_dash="dash", line_color="red", annotation_text="Karbon nötr noktası")
        fig_co2.update_layout(title="Kümülatif Net CO₂ Bilançosu (tCO₂)", xaxis_title="Yıl", yaxis_title="tCO₂",
                              height=340, margin=dict(t=40, b=10, l=10, r=10))
        st.plotly_chart(fig_co2, **GENIS)

        st.success(
            f"**Çevresel Değerlendirme:** Tesisin gömülü karbonu (**{kb['toplam_lce']:,.1f} tCO₂**), işletmenin ilk "
            f"**{kb['cpbt']:.2f} yılında** dengelenmektedir. 25 yıllık ömür boyunca brüt **{kb['brut_onlenen']:,.0f} tCO₂** emisyon "
            f"önlenir; gömülü karbon düşüldükten sonra net azaltım **{kb['net_onlenen']:,.0f} tCO₂**'dir."
        )

        st.markdown("#### Emisyon Faktörü Duyarlılığı (ETKB-EVÇED 2024)")
        kb_alt = karbon_bilancosu(res, bess_kapasite, ef_oz=EMISYON_KAPSAM2, ef_veris=EMISYON_KAPSAM2)
        kb_ayr = karbon_bilancosu(res, bess_kapasite, ef_oz=EMISYON_KAPSAM2, ef_veris=EMISYON_BIRLESIK_MARJ)
        ef_satir = []
        for ad, k_ in (("Baz: birleşik marj 0,6422 (tüm üretim)", kb),
                       ("Muhafazakâr alt sınır: 0,462 (tüm üretim)", kb_alt),
                       ("Ayrışık: 0,462 öz tüketim + 0,6422 veriş", kb_ayr)):
            s_ = sosyal_nbd(res, k_, 50, mod="karbon")
            ef_satir.append({"Senaryo": ad, "Brüt kaçınılan, 25 yıl (tCO₂)": f"{k_['brut_onlenen']:,.0f}",
                             "Net (− LCE) (tCO₂)": f"{k_['net_onlenen']:,.0f}", "CPBT (yıl)": f"{k_['cpbt']:.2f}",
                             "Sosyal NBD @50 €/tCO₂": para(s_["sosyal"])})
        st.markdown(tablo_html(pd.DataFrame(ef_satir)), unsafe_allow_html=True)
        st.caption(f"Kapsam 2 envanter azaltımı her üç senaryoda aynıdır (öz tüketim × {EMISYON_KAPSAM2:.3f}): 1. yıl "
                   f"{kb['yillik_kapsam2'][0]:,.1f} tCO₂-eşd. Sosyal NBD satırları 50 €/tCO₂ ve %{ENFLASYON * 100:.0f} artışla, "
                   f"δ = 1 (YEK-G satılmaz) varsayımıyla hesaplanır.")

        st.divider()
        st.markdown("### 🌍 Finansal NBD ve Sosyal NBD (Gölge Karbon Fiyatı)")
        st.markdown(
            "Kamu yatırımı değerlendirmesinde önlenen emisyonların toplumsal değeri, parametrik bir **gölge karbon fiyatı** ile "
            "parasallaştırılır. Bu değer finansal nakit akışına eklenmez; ayrı bir **Sosyal NBD** göstergesi olarak raporlanır. "
            "Sınırda karbon düzenleme mekanizması (SKDM) ürün ithalatına yöneliktir ve üniversitenin elektrik tüketimine doğrudan "
            "uygulanmaz; buradaki fiyat bir kamu değerleme parametresidir."
        )
        cevre_secim = st.radio(
            "Çevresel nitelik değerleme yolu (δ):",
            ("Gölge karbon fiyatı (δ = 1) — YEK-G satılmaz", "YEK-G sertifika satışı (δ = 0) — gölge karbon yazılmaz"),
            horizontal=True,
            help="Aynı enerjinin yenilenebilir niteliği iki kez değerlendirilmez: YEK-G belgesi satılırsa nitelik alıcıya geçer.")
        cevre_mod = "karbon" if cevre_secim.startswith("Gölge") else "yekg"
        sc1, sc2, sc3 = st.columns(3)
        with sc1:
            karbon_fiyati = st.slider("Gölge karbon fiyatı (€/tCO₂, 1. yıl)", 0, 100, 50, 5, disabled=(cevre_mod != "karbon"))
        with sc2:
            karbon_artis = st.slider("Gölge karbon fiyatı yıllık artışı (%)", 0.0, 6.0, ENFLASYON * 100, 0.5,
                                     disabled=(cevre_mod != "karbon")) / 100.0
        with sc3:
            yekg_fiyati = st.slider("YEK-G / yeşil sertifika değeri (€/MWh)", 0.00, 0.50, YEKG_FIYATI, 0.01, format="%.2f",
                                    disabled=(cevre_mod != "yekg"),
                                    help="Varsayılan 0,05 €/MWh: EPİAŞ YEK-G 2021–2026 işlem fiyatları (güneş kaynaklı "
                                         "belge işlemi gözlenmemiştir); tarama aralığı 0,00–0,50 €/MWh.")
        sn = sosyal_nbd(res, kb, karbon_fiyati, karbon_artis=karbon_artis, yekg_fiyati=yekg_fiyati, mod=cevre_mod)
        s1, s2, s3 = st.columns(3)
        s1.metric("Finansal NBD", para(sn["finansal"]))
        if cevre_mod == "karbon":
            s2.metric("Önlenen emisyon değeri − gömülü karbon (BD)", para(sn["karbon_bd"] - sn["lce_maliyeti"]),
                      f"önlenen {sn['karbon_bd']:,.0f} € − LCE {sn['lce_maliyeti']:,.0f} €", delta_color="off")
            adlar = ["Finansal NBD", "Önlenen emisyon değeri", "Gömülü karbon (t = 0)", "Kısmi sosyal NBD"]
            degerler = [sn["finansal"], sn["karbon_bd"], -sn["lce_maliyeti"], 0]
            olcu = ["absolute", "relative", "relative", "total"]
        else:
            s2.metric("YEK-G sertifika geliri (BD)", para(sn["yekg_bd"]))
            adlar = ["Finansal NBD", "YEK-G sertifika geliri", "Kısmi sosyal NBD"]
            degerler = [sn["finansal"], sn["yekg_bd"], 0]
            olcu = ["absolute", "relative", "total"]
        s3.metric("Kısmi Sosyal NBD", para(sn["sosyal"]), f"{sn['sosyal'] - sn['finansal']:+,.0f} € (finansal NBD'ye göre)")
        fig_sn = go.Figure(go.Waterfall(
            orientation="v", measure=olcu, x=adlar, y=degerler,
            text=[f"{v / 1000:,.0f} k€" for v in degerler[:-1]] + [f"{sn['sosyal'] / 1000:,.0f} k€"],
            textposition="outside"
        ))
        fig_sn.update_layout(title="Finansal NBD'den Kısmi Sosyal NBD'ye", yaxis_title="€", height=380,
                             margin=dict(t=45, b=10, l=10, r=10))
        st.plotly_chart(fig_sn, **GENIS)
        st.caption(
            f"NBD_sos = NBD_fin + δ·(Σ önlenen·p·(1+g)^(y−1)/(1+r)^y − LCE·p) + (1−δ)·Σ E_teslim·p_YEKG·(1+π)^(y−1)/(1+r)^y; "
            f"r = %{res['iskonto_eff'] * 100:.2f} (modelin iskonto oranı). Gömülü karbon kurulum anında gölge fiyatla düşülür. "
            f"YEK-G belgeleri satılırsa tesisin yenilenebilir niteliği üniversite tarafından ayrıca beyan edilemez; bu nedenle iki yol "
            f"birbirini dışlar. Diğer yolun bugünkü değeri bilgi amaçlıdır: "
            + (f"YEK-G yolu {sn['yekg_bd']:,.0f} €." if cevre_mod == "karbon"
               else f"gölge karbon yolu {sn['karbon_bd'] - sn['lce_maliyeti']:,.0f} € (p = {karbon_fiyati} €/tCO₂).")
        )

        st.divider()
        st.markdown("### Gömülü Karbon (LCE) Ayrıntıları")
        lce = [
            {"Kalem": "PV modülleri", "Birim LCE": "1.713 kgCO₂/kWp", "Miktar": f"{gecerli_kapasite:,.2f} kWp", "Alt Toplam (tCO₂)": f"{kb['modul_lce']:,.2f}"},
            {"Kalem": "Taşıyıcı sehpalar", "Birim LCE": "3,26 kgCO₂/kg", "Miktar": f"{kb['sehpa_kg']:,.0f} kg", "Alt Toplam (tCO₂)": f"{kb['sehpa_lce']:,.2f}"},
            {"Kalem": "İnvertörler", "Birim LCE": "323 kgCO₂ / 125 kW", "Miktar": f"{res['inv_toplam_kw']:,.0f} kWac ({res['inv_dagilim']})", "Alt Toplam (tCO₂)": f"{kb['inv_lce']:,.2f}"},
        ]
        if bess_kapasite > 0:
            lce.append({"Kalem": "Batarya sistemi (LFP)", "Birim LCE": "85 kgCO₂/kWh", "Miktar": f"{bess_kapasite:,} kWh", "Alt Toplam (tCO₂)": f"{kb['bess_lce']:,.2f}"})
        lce.append({"Kalem": "TOPLAM", "Birim LCE": "", "Miktar": "", "Alt Toplam (tCO₂)": f"{kb['toplam_lce']:,.2f}"})
        st.markdown(tablo_html(pd.DataFrame(lce)), unsafe_allow_html=True)
