import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import pydeck as pdk
import numpy as np
import os
import glob

st.set_page_config(page_title="ETÜ Kampüs GES Karar Destek Simülatörü", layout="wide")

# ==============================================================================
# OTURUM DURUMU VE SABİTLER (PVsyst VC2 - 07/12/2026 RAPORU BAZ ALINMIŞTIR)
# ==============================================================================
VARSAYILAN_BINALAR = [
    "Mühendislik Fakültesi", "Kütüphane", "İktisadi ve İdari Bilimler Fakültesi",
    "Garaj", "YÜTAM", "Sağlık Bilimleri Fakültesi", "Yemekhane", "Yaşam Merkezi",
    "Rektörlük", "Konukevi", "Fen ve Spor Bilimleri Fakültesi"
]

if "secili_binalar" not in st.session_state:
    st.session_state.secili_binalar = list(VARSAYILAN_BINALAR)

def sifirla():
    st.session_state.secili_binalar = []

def tam_kampus_sec():
    st.session_state.secili_binalar = list(VARSAYILAN_BINALAR)

# --- BİNA VERİTABANI ---
tum_binalar = {
    "Mühendislik Fakültesi": {"uygun": "Evet", "kwp": 423.40, "panel": 730, "lat": 39.91966, "lon": 41.24011, "not": "Tam güney 1. öncelik."},
    "Kütüphane": {"uygun": "Evet", "kwp": 200.68, "panel": 346, "lat": 39.91944, "lon": 41.23863, "not": "Çapraz beşik çatı."},
    "Rektörlük": {"uygun": "Evet", "kwp": 261.00, "panel": 450, "lat": 39.91802, "lon": 41.24109, "not": "Gölge payı bırakıldı."},
    "Garaj": {"uygun": "Evet", "kwp": 276.08, "panel": 476, "lat": 39.92882, "lon": 41.23732, "not": "İlk faz modellenen blok."},
    "YÜTAM": {"uygun": "Evet", "kwp": 215.76, "panel": 372, "lat": 39.92254, "lon": 41.24083, "not": "Temiz kırma çatı."},
    "Sağlık Bilimleri Fakültesi": {"uygun": "Evet", "kwp": 161.82, "panel": 279, "lat": 39.91804, "lon": 41.23716, "not": "Baca poligonu kesildi."},
    "Konukevi": {"uygun": "Evet", "kwp": 29.58, "panel": 51, "lat": 39.91939, "lon": 41.22548, "not": "Havalandırma boşluğu."},
    "Yemekhane": {"uygun": "Evet", "kwp": 156.60, "panel": 270, "lat": 39.92210, "lon": 41.23636, "not": "Eğimli kavisli çatı."},
    "Yaşam Merkezi": {"uygun": "Evet", "kwp": 98.02, "panel": 169, "lat": 39.92137, "lon": 41.23516, "not": "Serbest çokgen yerleşim."},
    "İktisadi ve İdari Bilimler Fakültesi": {"uygun": "Evet", "kwp": 298.70, "panel": 515, "lat": 39.91727, "lon": 41.23575, "not": "5 aktif yüzey modeli."},
    "Fen ve Spor Bilimleri Fakültesi": {"uygun": "Evet", "kwp": 116.58, "panel": 201, "lat": 39.92621, "lon": 41.24123, "not": "Sadece idari kanat."},

    "Spor Salonu": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92667, "lon": 41.24044, "not": "Kavisli (tonoz/membran) statik elverişsiz."},
    "Tribün": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92537, "lon": 41.23610, "not": "Konsol çelik kar yükü çökme riski."},
    "Cami": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92355, "lon": 41.23582, "not": "Kubbeli mimari uygun değil."},
    "Kız Yurdu": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92073, "lon": 41.22391, "not": "Bağımsız abonelik (mahsuplaşma dışı)."},
    "Lojmanlar": {"uygun": "Hayır", "kwp": 0, "panel": 0, "lat": 39.92208, "lon": 41.21847, "not": "Bireysel mesken (Aras Elektrik) aboneliği."}
}

# --- GERÇEK ETÜ ELEKTRİK TÜKETİM VERİLERİ (2023-2025) ---
ETU_TUKETIM = {
    "2023": 3_983_231.00,
    "2024": 3_693_674.00,
    "2025": 3_900_128.72,  # Kurumsal tüketim kaydındaki 3 900 128 720 ifadesi 3 ondalıklı küsürat (3.900.128,720 kWh) olarak işlenmiştir.
}
ETU_ORT_TUKETIM = float(np.mean(list(ETU_TUKETIM.values())))

# --- PVSYST VC2 BAZ PARAMETRELERİ ---
CAP_FULL = 2238.22           # kWp (3859 x 580 Wp)
PANEL_FULL = 3859            # Adet
INV_FULL = 16                # Adet (Sunny Tripower 125)
GEN_FULL = 3_617_987.0       # kWh/yıl
ESOLAR_FULL = 1_260_624.0    # kWh/yıl (Öz tüketim)
EGRID_FULL = 2_357_363.0     # kWh/yıl (Şebekeye satış)
EUSER_PVSYST = 2_073_000.0   # kWh/yıl (PVsyst modelindeki kampüs yük profili)

# Dinamik öz tüketim doygunluk katsayısı (tam kampüste birebir 1.260.624 kWh verir)
E_MAX_DAY = 1_420_000.0
K_SAT = -np.log(1.0 - ESOLAR_FULL / E_MAX_DAY)

# ==============================================================================
# YARDIMCI FİNANSAL VE MÜHENDİSLİK EKONOMİSİ FONKSİYONLARI
# ==============================================================================
def resim_bul(dosya_adi_koku):
    bulunan = glob.glob(f"{dosya_adi_koku}.*")
    return bulunan[0] if bulunan else None

def ivo_hesapla(nakit_akislari):
    """NŞD = 0 denklemini sağlayan İç Verim Oranını (İVO/IRR) ikiye bölme yöntemiyle hesaplar."""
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

def faktor_p_a(i, n):
    if i == 0:
        return float(n)
    return ((1.0 + i) ** n - 1.0) / (i * ((1.0 + i) ** n))

def faktor_a_p(i, n):
    return 1.0 / faktor_p_a(i, n)

def faktor_a_f(i, n):
    if i == 0:
        return 1.0 / float(n)
    return i / (((1.0 + i) ** n) - 1.0)

def faktor_f_p(i, n):
    return (1.0 + i) ** n

def amortisman_programi(capex, n_yil=10, yontem="Doğrusal (DA)"):
    """10 yıllık VUK amortisman paylarını ve defter değerlerini hesaplar (HD = 0)."""
    paylar = []
    defter = []
    kalan = capex
    if yontem == "Doğrusal (DA)":
        yillik = capex / n_yil
        for _ in range(n_yil):
            paylar.append(yillik)
            kalan = max(0.0, kalan - yillik)
            defter.append(kalan)
    elif yontem == "YTAA":
        toplam_yil = n_yil * (n_yil + 1) / 2.0
        for t in range(1, n_yil + 1):
            ap = ((n_yil - t + 1) / toplam_yil) * capex
            paylar.append(ap)
            kalan = max(0.0, kalan - ap)
            defter.append(kalan)
    else:  # ÇABA -> Doğrusala Dönüşen Karma (VUK %20, son yılda bakiye kapanır)
        oran_caba = min(0.40, 2.0 / n_yil)
        donusum_yapildi = False
        da_sabit = 0.0
        for t in range(1, n_yil + 1):
            kalan_omur = n_yil - t + 1
            if not donusum_yapildi:
                ap_caba = kalan * oran_caba
                ap_da = kalan / kalan_omur
                if ap_da >= ap_caba:
                    donusum_yapildi = True
                    da_sabit = ap_da
                    ap = da_sabit
                else:
                    ap = ap_caba
            else:
                ap = da_sabit
            paylar.append(ap)
            kalan = max(0.0, kalan - ap)
            defter.append(kalan)
    return paylar, defter

def simulasyon_hesapla(
    kwp,
    panels,
    bess_kwh=0.0,
    bess_birim_fiyat=250.0,
    inv_yenileme_modu="pvsyst",
    iskonto=0.075,
    vergi_orani=0.0,
    amortisman_yontemi="Doğrusal (DA)"
):
    """
    Seçili kapasite ve parametrelere göre 25 yıllık nakit akışı ve
    Mühendislik Ekonomisi metriklerini (NŞD, İVO, EDYM, EDYK, LCOE, GÖS) hesaplar.
    Tam kampüs (11 bina, BESS=0, pvsyst modu, vergi=0, iskonto=%7.5) seçildiğinde
    PVsyst VC2 raporu ile birebir aynı sonuçları üretir.
    """
    oran = kwp / CAP_FULL if kwp > 0 else 0.0
    inv_sayisi = 16 if oran >= 0.999 else max(1, int(np.ceil(kwp / 140.0)))

    # 1. CAPEX KIRILIMI (Sabit + Kademeli İnvertör + Değişken Maliyetler)
    capex_modul = panels * 120.00
    capex_sehpa = panels * 41.50
    capex_modul_kurulum = panels * 30.65
    capex_inv_ekipman = inv_sayisi * 5500.00
    capex_inv_kurulum = inv_sayisi * 1500.00

    capex_etut = 9000.00                       # Sabit (Mühendislik 5k + Ruhsat 3k + Ekonomik 1k)
    capex_izleme_olcum = 3000.00               # Sabit (SCADA ekran 1.5k + Piranometre 1.5k)
    capex_ayar_sevkiyat_baz = 3500.00          # Sabit (Ayarlamalar 1.5k + Sevkiyat baz 2k)
    capex_sebeke_baz = 5000.00                 # Sabit (OG/AG bağlantı proje baz bedeli)
    capex_sabit = capex_etut + capex_izleme_olcum + capex_ayar_sevkiyat_baz + capex_sebeke_baz  # 20.500 EUR

    capex_bos_deg = 151500.00 * oran           # Donatı 100k + Kablo 45k + Kutu 4.5k + Parafudr 2k
    capex_sebeke_deg = 160000.00 * oran        # Şebeke bağlantısı kapasiteye bağlı (165k - 5k)
    capex_arazi_haz = 85000.00 * oran          # Arazi hazırlığı
    capex_sevkiyat_deg = 10000.00 * oran       # Sevkiyat değişken (12k - 2k)
    capex_sigorta_kur = 1500.00 * oran         # Kurulum/sevkiyat sigortası
    capex_diger_deg = capex_bos_deg + capex_sebeke_deg + capex_arazi_haz + capex_sevkiyat_deg + capex_sigorta_kur  # 408.000 * oran

    capex_pv = capex_sabit + capex_inv_ekipman + capex_inv_kurulum + capex_modul + capex_sehpa + capex_modul_kurulum + capex_diger_deg
    capex_bess = bess_kwh * bess_birim_fiyat
    capex_toplam = capex_pv + capex_bess

    # 2. OPEX (1. YIL = Tam kampüste 2.500 sabit + 29.778 değişken = 32.278 EUR)
    opex_sabit = 2500.00
    opex_deg = 29778.00 * oran
    opex_bess = capex_bess * 0.015             # BESS yıllık bakım (%1.5 CAPEX)
    opex_y1 = opex_sabit + opex_deg + opex_bess

    # 3. ENERJİ ÜRETİMİ VE DİNAMİK ÖZ TÜKETİM / ŞEBEKE SATIŞI
    uretim_y1 = GEN_FULL * oran
    esolar_baz = min(uretim_y1 * 0.95, E_MAX_DAY * (1.0 - np.exp(-K_SAT * oran)))
    egrid_baz = max(0.0, uretim_y1 - esolar_baz)

    if bess_kwh > 0 and egrid_baz > 0:
        rte = 0.88                             # Gidiş-dönüş verimi
        dod = 0.85                             # Kullanılabilir deşarj derinliği
        yillik_cevrim = 320.0                  # Yıllık etkin döngü
        max_depolanan = bess_kwh * dod * yillik_cevrim
        gece_ihtiyaci = max(0.0, EUSER_PVSYST - esolar_baz)
        kaydirilan_giris = min(egrid_baz, max_depolanan, gece_ihtiyaci / rte)
        esolar_y1 = esolar_baz + (kaydirilan_giris * rte)
        egrid_y1 = egrid_baz - kaydirilan_giris
    else:
        esolar_y1 = esolar_baz
        egrid_y1 = egrid_baz

    # 4. 25 YILLIK NAKİT AKIŞI TABLOSU
    enflasyon = 0.02
    bozunum = 0.004
    tarife_satis_y1 = 0.04720                  # LÜ-2 dağıtım bedeli düşülmüş net satış tarifesi
    tarife_oztuk_y1 = 0.12000                  # SKTT öz tüketim birim değeri

    ilk_satis_geliri = egrid_y1 * tarife_satis_y1
    ilk_oztuk_tasarruf = esolar_y1 * tarife_oztuk_y1

    amort_10, defter_10 = amortisman_programi(capex_toplam, n_yil=10, yontem=amortisman_yontemi)

    nakit_akislari = [-capex_toplam]           # Vergi sonrası (t=0..25)
    nakit_akislari_vo = [-capex_toplam]        # Vergi öncesi (t=0..25)
    tablo = [{
        "Yıl": 0, "Elektrik Satışı": 0.0, "Öz Kaynak": capex_toplam,
        "İşletme Gideri": 0.0, "Amortisman Payı": 0.0, "Vergiye Tabi Gelir": 0.0,
        "Vergiler": 0.0, "Net Kâr": 0.0, "Öz Tüketim Tasarrufu": 0.0,
        "Vergi Öncesi N.A.": -capex_toplam,
        "Yıllık Net Nakit Akışı": -capex_toplam, "İskontolu Nakit Akışı": -capex_toplam,
        "Birikmiş İskontolu Kâr": -capex_toplam, "Birikmiş Basit Nakit": -capex_toplam,
        "% İtfa": 0.0
    }]

    gsd = 0.0
    msd = capex_toplam
    kum_isk = -capex_toplam
    kum_basit = -capex_toplam
    gos_isk = None
    gos_basit = None
    pv_uretim = 0.0
    devreden_zarar = 0.0
    vergi_kalkani_pv = 0.0
    vergi_kalkani_top = 0.0

    for yil in range(1, 26):
        if yil <= 10:
            satis = ilk_satis_geliri * ((1.0 - bozunum) ** (yil - 1)) * ((1.0 + enflasyon) ** (yil - 1))
        else:
            satis_y10 = ilk_satis_geliri * ((1.0 - bozunum) ** 9) * ((1.0 + enflasyon) ** 9)
            satis = satis_y10 * (1.0 - 0.37) * ((1.0 - bozunum) ** (yil - 10))

        tasarruf = ilk_oztuk_tasarruf * ((1.0 - bozunum) ** (yil - 1)) * ((1.0 + enflasyon) ** (yil - 1))
        opex = opex_y1 * ((1.0 + enflasyon) ** (yil - 1))

        if inv_yenileme_modu == "pvsyst":
            if yil in (12, 25):
                opex += (capex_inv_ekipman / 12.0) * ((1.0 + enflasyon) ** (yil - 1))
        else:
            if yil == 12:
                opex += capex_inv_ekipman * ((1.0 + enflasyon) ** (yil - 1))

        if bess_kwh > 0 and yil == 12:
            opex += (capex_bess * 0.60) * ((1.0 + enflasyon) ** (yil - 1))

        amortis = amort_10[yil - 1] if yil <= 10 else 0.0

        net_kar_vo = satis - opex
        vo_nakit = satis + tasarruf - opex
        if vergi_orani == 0:
            vergi_tabi = max(0.0, net_kar_vo - amortis)
        else:
            ham_matrah = vo_nakit - amortis - devreden_zarar
            if ham_matrah < 0:
                devreden_zarar = abs(ham_matrah)
                vergi_tabi = 0.0
            else:
                devreden_zarar = 0.0
                vergi_tabi = ham_matrah
        vergi = vergi_tabi * vergi_orani
        net_nakit = vo_nakit - vergi

        # Amortisman olmasaydı ödenecek vergi ile fiili vergi arasındaki fark = Vergi Kalkanı
        vergi_amortsiz = max(0.0, vo_nakit) * vergi_orani
        yillik_kalkan = max(0.0, vergi_amortsiz - vergi)

        nakit_akislari_vo.append(vo_nakit)
        nakit_akislari.append(net_nakit)

        df_t = 1.0 / ((1.0 + iskonto) ** yil)
        gsd += (satis + tasarruf) * df_t
        msd += (opex + vergi) * df_t
        pv_uretim += (uretim_y1 * ((1.0 - bozunum) ** (yil - 1))) * df_t
        vergi_kalkani_top += yillik_kalkan
        vergi_kalkani_pv += yillik_kalkan * df_t

        isk_na = net_nakit * df_t
        onceki_isk = kum_isk
        kum_isk += isk_na
        if gos_isk is None and kum_isk >= 0:
            gos_isk = (yil - 1) + abs(onceki_isk) / (kum_isk - onceki_isk)

        onceki_basit = kum_basit
        kum_basit += net_nakit
        if gos_basit is None and kum_basit >= 0:
            gos_basit = (yil - 1) + abs(onceki_basit) / (kum_basit - onceki_basit)

        tablo.append({
            "Yıl": yil, "Elektrik Satışı": satis, "Öz Kaynak": 0.0,
            "İşletme Gideri": opex, "Amortisman Payı": amortis,
            "Vergiye Tabi Gelir": vergi_tabi, "Vergiler": vergi,
            "Net Kâr": net_kar_vo - vergi, "Öz Tüketim Tasarrufu": tasarruf,
            "Vergi Öncesi N.A.": vo_nakit,
            "Yıllık Net Nakit Akışı": net_nakit, "İskontolu Nakit Akışı": isk_na,
            "Birikmiş İskontolu Kâr": kum_isk, "Birikmiş Basit Nakit": kum_basit,
            "% İtfa": (kum_isk + capex_toplam) / capex_toplam * 100.0
        })

    nbd = gsd - msd
    ngd = nbd * faktor_f_p(iskonto, 25)
    ap_25 = faktor_a_p(iskonto, 25)
    edyg = gsd * ap_25
    edym = msd * ap_25
    edyk = nbd * ap_25
    lcoe = msd / pv_uretim if pv_uretim > 0 else 0.0
    ivo = ivo_hesapla(nakit_akislari)
    ivo_vo = ivo_hesapla(nakit_akislari_vo)
    roi = (nbd / capex_toplam) * 100.0 if capex_toplam > 0 else 0.0

    top_opex_25 = sum(row["İşletme Gideri"] for row in tablo[1:])
    ort_opex_enf = top_opex_25 / 25.0

    return {
        "oran": oran, "inv_sayisi": inv_sayisi,
        "capex_toplam": capex_toplam, "capex_pv": capex_pv, "capex_bess": capex_bess,
        "capex_sabit": capex_sabit, "capex_modul": capex_modul, "capex_sehpa": capex_sehpa,
        "capex_modul_kurulum": capex_modul_kurulum, "capex_inv_ekipman": capex_inv_ekipman,
        "capex_inv_kurulum": capex_inv_kurulum, "capex_bos_deg": capex_bos_deg,
        "capex_sebeke": capex_sebeke_baz + capex_sebeke_deg, "capex_arazi_haz": capex_arazi_haz,
        "capex_etut": capex_etut, "capex_izleme_olcum": capex_izleme_olcum,
        "capex_sevkiyat_ayar": capex_ayar_sevkiyat_baz + capex_sevkiyat_deg,
        "capex_sigorta_kur": capex_sigorta_kur,
        "ozgul_capex": capex_toplam / (kwp * 1000.0) if kwp > 0 else 0.0,
        "opex_y1": opex_y1, "opex_sabit": opex_sabit, "opex_deg": opex_deg,
        "opex_bess": opex_bess, "ort_opex_enf": ort_opex_enf,
        "uretim_y1": uretim_y1, "esolar_y1": esolar_y1, "egrid_y1": egrid_y1,
        "oztuketim_orani": (esolar_y1 / uretim_y1 * 100.0) if uretim_y1 > 0 else 0.0,
        "gsd": gsd, "msd": msd, "nbd": nbd, "ngd": ngd,
        "edyg": edyg, "edym": edym, "edyk": edyk, "lcoe": lcoe,
        "ivo": ivo, "ivo_vo": ivo_vo, "roi": roi,
        "gos_isk": gos_isk, "gos_basit": gos_basit,
        "vergi_kalkani_top": vergi_kalkani_top, "vergi_kalkani_pv": vergi_kalkani_pv,
        "nakit_akislari": nakit_akislari, "nakit_akislari_vo": nakit_akislari_vo,
        "tablo": pd.DataFrame(tablo)
    }

def invertor_yenileme_vergi_analizi(
    inv_p,
    degerlendirme_yili,
    eski_yillik_masraf,
    yeni_yillik_masraf,
    piyasa_hurda_orani,
    vergi_orani,
    i_vo,
    n_kalan=10
):
    """
    Mevcut (eski) invertör grubunu elde tutma ile yeni (aday) invertörle yenileme kararını
    hem vergi öncesi hem de vergi sonrası (sermaye kaybı/kazancı ve amortisman kalkanı dahil)
    Artımlı İVO (ΔİVO) ve EDYM yöntemleriyle hesaplar.
    """
    ap_eski_ilk = inv_p / 10.0  # VUK 10 yıl doğrusal amortisman, HD=0
    birikmis_ap = min(degerlendirme_yili, 10) * ap_eski_ilk
    dd_eski = max(0.0, inv_p - birikmis_ap)
    kalan_vuk_yil = max(0, 10 - degerlendirme_yili)

    piyasa_eski_t0 = inv_p * piyasa_hurda_orani
    ap_yeni = inv_p / 10.0

    # --- VERGİ ÖNCESİ ---
    cf_a_vo = [-piyasa_eski_t0] + [-eski_yillik_masraf] * n_kalan
    cf_b_vo = [-inv_p] + [-yeni_yillik_masraf] * n_kalan
    fark_vo = [b - a for a, b in zip(cf_a_vo, cf_b_vo)]
    delta_ivo_vo = ivo_hesapla(fark_vo)

    edym_a_vo = piyasa_eski_t0 * faktor_a_p(i_vo, n_kalan) + eski_yillik_masraf
    edym_b_vo = inv_p * faktor_a_p(i_vo, n_kalan) + yeni_yillik_masraf

    # --- VERGİ SONRASI ---
    i_vs = i_vo * (1.0 - vergi_orani)

    # 1. Aşama: Tek seferlik sermaye kaybı / kazancı vergi etkisi
    sermaye_farki = dd_eski - piyasa_eski_t0  # (+) Sermaye Kaybı -> Vergi kazancı; (-) Sermaye Kazancı -> Vergi yükü
    vergi_etkisi_t0 = sermaye_farki * vergi_orani
    vsd_eski_t0 = piyasa_eski_t0 + vergi_etkisi_t0  # Eski ekipmanı satmamanın vergi sonrası fırsat maliyeti

    # 2. Aşama: Yıllık işletme gideri + amortisman vergi avantajı
    cf_a_vs = [-vsd_eski_t0]
    for t in range(1, n_kalan + 1):
        ap_t = ap_eski_ilk if t <= kalan_vuk_yil else 0.0
        vergi_av = (eski_yillik_masraf + ap_t) * vergi_orani
        cf_a_vs.append(-(eski_yillik_masraf - vergi_av))

    cf_b_vs = [-inv_p]
    for t in range(1, n_kalan + 1):
        ap_t = ap_yeni if t <= 10 else 0.0
        vergi_av = (yeni_yillik_masraf + ap_t) * vergi_orani
        cf_b_vs.append(-(yeni_yillik_masraf - vergi_av))

    fark_vs = [b - a for a, b in zip(cf_a_vs, cf_b_vs)]
    delta_ivo_vs = ivo_hesapla(fark_vs)

    msd_a_vs = sum(-c / ((1.0 + i_vs) ** t) for t, c in enumerate(cf_a_vs))
    msd_b_vs = sum(-c / ((1.0 + i_vs) ** t) for t, c in enumerate(cf_b_vs))
    edym_a_vs = msd_a_vs * faktor_a_p(i_vs, n_kalan)
    edym_b_vs = msd_b_vs * faktor_a_p(i_vs, n_kalan)

    return {
        "dd_eski": dd_eski, "piyasa_eski_t0": piyasa_eski_t0, "kalan_vuk_yil": kalan_vuk_yil,
        "sermaye_farki": sermaye_farki, "vergi_etkisi_t0": vergi_etkisi_t0, "vsd_eski_t0": vsd_eski_t0,
        "i_vs": i_vs, "delta_ivo_vo": delta_ivo_vo, "delta_ivo_vs": delta_ivo_vs,
        "edym_a_vo": edym_a_vo, "edym_b_vo": edym_b_vo,
        "edym_a_vs": edym_a_vs, "edym_b_vs": edym_b_vs,
        "cf_a_vo": cf_a_vo, "cf_b_vo": cf_b_vo, "fark_vo": fark_vo,
        "cf_a_vs": cf_a_vs, "cf_b_vs": cf_b_vs, "fark_vs": fark_vs,
        "ap_eski_ilk": ap_eski_ilk, "ap_yeni": ap_yeni
    }

# ==============================================================================
# SOL PANEL (KDS KONTROL PANELİ)
# ==============================================================================
st.sidebar.header("KDS Kontrol Paneli")

gorunum = st.sidebar.radio(
    "Görüntülenecek Sayfa:",
    (
        "Ana KDS Simülatörü",
        "Mühendislik Ekonomisi",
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
col_btn1.button("Tam Kampüs", on_click=tam_kampus_sec, type="primary", use_container_width=True)
col_btn2.button("Sıfırla", on_click=sifirla, use_container_width=True)

st.sidebar.markdown("---")
st.sidebar.subheader("Ekonomik & Vergi Parametreleri")

iskonto_yuzde = st.sidebar.slider(
    "Sermaye Maliyeti / İskonto Oranı (%)",
    min_value=3.0, max_value=15.0, value=7.5, step=0.5,
    help="Türkiye EUR Eurobond getirisi ve proje risk primi baz alınarak %7,50 varsayılan belirlenmiştir."
)
iskonto_orani = iskonto_yuzde / 100.0

vergi_yuzde = st.sidebar.slider(
    "Kurumlar Vergisi Oranı (%)",
    min_value=0, max_value=40, value=0, step=5,
    help="%0: Kamu / ETÜ bütçesi (vergi muafiyeti, PVsyst VC2 baz senaryo). %25: Türkiye KVK Md. 32 standart kurumlar vergisi oranı (YİD / ESCO / İktisadi İşletme senaryosu)."
)
vergi_orani = vergi_yuzde / 100.0
if vergi_yuzde == 0:
    st.sidebar.caption("🏛️ Aktif Model: Kamu / ETÜ (%0 Vergi — PVsyst VC2 Baz)")
else:
    st.sidebar.caption(f"🏢 Aktif Model: Ticari / YİD (%{vergi_yuzde} Kurumlar Vergisi)")

amort_secim = st.sidebar.selectbox(
    "Amortisman Yöntemi (10 Yıl VUK):",
    ("Doğrusal (DA)", "Karma (ÇABA → DA)", "YTAA"),
    help="Vergi sonrası analizlerde matrahtan düşülecek 10 yıllık amortisman yöntemini belirler."
)
amort_kod = "Doğrusal (DA)" if "Doğrusal" in amort_secim else ("YTAA" if amort_secim == "YTAA" else "Karma")

inv_mod_secim = st.sidebar.radio(
    "12. Yıl İnvertör Yenileme Modeli:",
    (
        "PVsyst VC2 Baz Modu (Yıllık Karşılık)",
        "Gerçekçi Yenileme (12. Yıl Toplu 88.000 €)"
    ),
    help="PVsyst VC2 raporuyla birebir eşleşme için ilk seçenek; 12. yılda toplu nakit çıkışı için ikinci seçenek kullanılır."
)
inv_mod_kod = "pvsyst" if "PVsyst" in inv_mod_secim else "gercek"

st.sidebar.markdown("**Batarya Depolama (BESS)**")
bess_kapasite = st.sidebar.slider(
    "BESS Kapasitesi (kWh)",
    min_value=0, max_value=3000, value=0, step=250,
    help="0 kWh bırakıldığında bataryasız PVsyst VC2 baz raporu ile birebir aynı sonucu verir."
)
bess_birim_cost = st.sidebar.slider(
    "BESS Birim Maliyeti (€/kWh)",
    min_value=100, max_value=450, value=250, step=10,
    disabled=(bess_kapasite == 0),
    help="Endüstriyel LFP batarya sistemleri için tipik tahmini piyasa ortalaması ~250 €/kWh civarındadır."
)
if bess_kapasite == 0:
    st.sidebar.caption("💡 Birim maliyeti değiştirmek için önce BESS kapasitesi seçin.")

# --- SEÇİLİ BİNA HESAPLARI ---
gecerli_kapasite = 0.0
toplam_panel = 0
harita_verisi = []
gecerli_bina_isimleri = []
reddedilen_binalar = []

for bina in secilen_binalar:
    if tum_binalar[bina]["uygun"] == "Hayır":
        reddedilen_binalar.append((bina, tum_binalar[bina]["not"]))
    else:
        gecerli_kapasite += tum_binalar[bina]["kwp"]
        toplam_panel += tum_binalar[bina]["panel"]
        gecerli_bina_isimleri.append(bina)
        harita_verisi.append({
            "Bina_Adi": bina, "Kapasite_kWp": tum_binalar[bina]["kwp"],
            "Enlem": tum_binalar[bina]["lat"], "Boylam": tum_binalar[bina]["lon"]
        })

if gecerli_kapasite > 0:
    res = simulasyon_hesapla(
        kwp=gecerli_kapasite,
        panels=toplam_panel,
        bess_kwh=bess_kapasite,
        bess_birim_fiyat=bess_birim_cost,
        inv_yenileme_modu=inv_mod_kod,
        iskonto=iskonto_orani,
        vergi_orani=vergi_orani,
        amortisman_yontemi=amort_kod
    )
    oran = res["oran"]
    inv_sayisi = res["inv_sayisi"]
else:
    res = None
    oran = 0.0
    inv_sayisi = 0

# ==============================================================================
# ÜST BAŞLIK VE LOGO
# ==============================================================================
col_title, col_logo = st.columns([8, 1])
with col_title:
    st.title("ETÜ Kampüs GES Karar Destek Simülatörü")
with col_logo:
    if os.path.exists("etu_logo.png"):
        st.image("etu_logo.png", use_container_width=True)

# ==============================================================================
# 1. ANA KDS SİMÜLATÖRÜ
# ==============================================================================
if gorunum == "Ana KDS Simülatörü":

    for bina_adi, sebep in reddedilen_binalar:
        st.error(f"❌ **{bina_adi} Kurulum Onayı Reddedildi!** {sebep}")

    if res is not None:
        st.success(
            f"✅ PVsyst VC2 Modeli Aktif: Seçilen **{len(gecerli_bina_isimleri)} bina** "
            f"({toplam_panel:,} panel, **{gecerli_kapasite:,.2f} kWp**, {inv_sayisi} invertör) simüle edildi."
        )

        # --- TEMEL FİNANSAL METRİKLER ---
        st.markdown("### 📊 Mühendislik Ekonomisi ve Teknik Parametreler")
        st.info(
            f"**Panel:** JinkoSolar JKM-580N-72HL4-V N-Type (580 Wp) | "
            f"**İnvertör:** SMA Sunny Tripower 125 ({inv_sayisi} Adet) | "
            f"**Özgül Yatırım:** {res['ozgul_capex']:.2f} €/Wp | "
            f"**Öz Tüketim Payı:** %{res['oztuketim_orani']:.1f} | "
            f"**İskonto:** %{iskonto_yuzde:.1f} | **Vergi:** %{vergi_yuzde}"
        )

        f1, f2, f3, f4, f5, f6 = st.columns(6)
        f1.metric("Toplam CAPEX", f"{res['capex_toplam']:,.0f} €")
        f2.metric("1. Yıl OPEX", f"{res['opex_y1']:,.0f} €/Yıl")
        f3.metric("LCOE", f"{res['lcoe']:.4f} €/kWh")

        if res["nbd"] > 0:
            f4.metric("NBD (25 Yıl)", f"+{res['nbd']:,.0f} €", "Fizibl")
        else:
            f4.metric("NBD (25 Yıl)", f"{res['nbd']:,.0f} €", "-Zarar")

        if res["ivo"] is not None:
            ivo_yuzde = res["ivo"] * 100.0
            fark_ivo = ivo_yuzde - iskonto_yuzde
            ivo_etiket = "Vergi Sonrası İVO" if vergi_yuzde > 0 else "İKO / İVO"
            f5.metric(ivo_etiket, f"%{ivo_yuzde:.2f}", f"{fark_ivo:+.2f} puan vs SM")
        else:
            f5.metric("İKO / İVO", "Hesaplanamaz", "-Negatif Akış")

        if res["gos_isk"] is not None:
            f6.metric("İskontolu GÖS", f"{res['gos_isk']:.1f} Yıl", f"Basit: {res['gos_basit']:.1f} Yıl")
        else:
            f6.metric("İskontolu GÖS", "> 25 Yıl", "-Geri Dönmez")

        # --- DİNAMİK YÖNETİCİ KARAR ÖZETİ ---
        karsilama_ort = (res["uretim_y1"] / ETU_ORT_TUKETIM) * 100.0
        if res["nbd"] > 0 and (res["ivo"] is not None and res["ivo"] >= iskonto_orani):
            st.success(
                f"**Karar Değerlendirmesi:** Seçilen **{len(gecerli_bina_isimleri)} bina ({gecerli_kapasite:,.2f} kWp)** konfigürasyonu, "
                f"%{iskonto_yuzde:.1f} sermaye maliyeti ve %{vergi_yuzde} kurumlar vergisi altında **+{res['nbd']:,.0f} €** Net Bugünkü Değer ve "
                f"**%{res['ivo']*100:.2f}** İç Verim Oranı üreterek ekonomik olarak **kabul edilebilir (fizibl)** bölgededir. "
                f"Tesis, ETÜ'nün 2023–2025 ortalama elektrik tüketiminin **%{karsilama_ort:.1f}**'ini yıllık bazda karşılamaktadır."
            )
        else:
            st.error(
                f"**Karar Değerlendirmesi:** Seçilen parametrelerde Net Bugünkü Değer (**{res['nbd']:,.0f} €**) negatif bölgededir ve "
                f"yatırım %{iskonto_yuzde:.1f} sermaye maliyeti eşiğini karşılamamaktadır. "
                f"Sabit yatırım maliyetlerini paylaşmak için kurulu kapasiteyi artırmanız veya BESS/vergi parametrelerini gözden geçirmeniz önerilir."
            )

        # --- KAMPÜS ELEKTRİK TÜKETİMİ (2023-2025) VS PROJE ÜRETİMİ ---
        st.divider()
        st.markdown("### ⚡ ETÜ Gerçek Elektrik Tüketimi (2023–2025) vs. Planlanan GES Üretimi")

        t1, t2, t3, t4, t5 = st.columns(5)
        t1.metric("2023 Tüketimi", f"{ETU_TUKETIM['2023']:,.0f} kWh")
        t2.metric("2024 Tüketimi", f"{ETU_TUKETIM['2024']:,.0f} kWh")
        t3.metric("2025 Tüketimi", f"{ETU_TUKETIM['2025']:,.2f} kWh")
        t4.metric("Seçili GES Üretimi", f"{res['uretim_y1']:,.0f} kWh/Yıl")
        t5.metric("Ort. Tüketim Karşılama", f"%{karsilama_ort:.1f}", f"3 Yıl Ort: {ETU_ORT_TUKETIM/1e6:.2f} GWh")

        st.caption(
            "Not: 2025 yılı tüketim verisi (üniversite enerji kaydındaki 3 900 128 720 ifadesi, 2023–2024 ölçeğiyle tutarlı olacak şekilde "
            "3.900.128,72 kWh olarak) modele işlenmiştir. Seçilen binalar değiştikçe GES üretimi ve karşılama oranı dinamik olarak güncellenir."
        )

        fig_tuk = go.Figure()
        fig_tuk.add_trace(go.Bar(
            x=["2023 Tüketimi", "2024 Tüketimi", "2025 Tüketimi", "3 Yıl Ortalama", "Planlanan GES Üretimi"],
            y=[
                ETU_TUKETIM["2023"] / 1000.0,
                ETU_TUKETIM["2024"] / 1000.0,
                ETU_TUKETIM["2025"] / 1000.0,
                ETU_ORT_TUKETIM / 1000.0,
                res["uretim_y1"] / 1000.0
            ],
            marker_color=["#4A90E2", "#4A90E2", "#4A90E2", "#7F8C8D", "#2ECC71"],
            text=[
                f"{ETU_TUKETIM['2023']/1000:,.0f} MWh",
                f"{ETU_TUKETIM['2024']/1000:,.0f} MWh",
                f"{ETU_TUKETIM['2025']/1000:,.0f} MWh",
                f"{ETU_ORT_TUKETIM/1000:,.0f} MWh",
                f"{res['uretim_y1']/1000:,.0f} MWh"
            ],
            textposition="outside"
        ))
        fig_tuk.update_layout(
            title="ETÜ Yıllık Elektrik Tüketimi ile Seçili GES Üretimi Karşılaştırması (MWh/Yıl)",
            yaxis_title="Enerji (MWh/Yıl)",
            height=340,
            margin=dict(t=45, b=10, l=10, r=10)
        )
        st.plotly_chart(fig_tuk, use_container_width=True)

        # --- 25 YILLIK KÜMÜLATİF NAKİT AKIŞI GRAFİĞİ ---
        df_t = res["tablo"]
        fig_amort = go.Figure()
        fig_amort.add_trace(go.Scatter(
            x=df_t["Yıl"], y=df_t["Birikmiş İskontolu Kâr"],
            mode="lines+markers", name=f"İskontolu Kümülatif Nakit (i=%{iskonto_yuzde:.1f})",
            line=dict(color="mediumseagreen", width=3)
        ))
        fig_amort.add_trace(go.Scatter(
            x=df_t["Yıl"], y=df_t["Birikmiş Basit Nakit"],
            mode="lines", name="İskontosuz (Basit) Kümülatif Nakit",
            line=dict(color="royalblue", width=2, dash="dot")
        ))
        fig_amort.add_hline(y=0, line_dash="dash", line_color="red", annotation_text="Başabaş Noktası (Geri Ödeme)")
        fig_amort.update_layout(
            title="25 Yıllık Kümülatif Nakit Akışı (İskontolu vs. Basit Geri Ödeme)",
            xaxis_title="Yıl", yaxis_title="Avro (€)", height=340, margin=dict(t=40, b=0, l=0, r=0)
        )
        st.plotly_chart(fig_amort, use_container_width=True)

        st.divider()

        # --- KAMPÜS PLANI KONSEPT İLLÜSTRASYONU ---
        st.markdown("### ☀️ ETÜ Kampüs GES Konsept İllüstrasyonu")
        kampus_plani_yolu = resim_bul("Kampus_Plani_Temiz")
        if kampus_plani_yolu:
            st.image(kampus_plani_yolu, use_container_width=True)
            st.caption("Erzurum Teknik Üniversitesi kampüsü genel görünümü ve planlanan GES kurulum noktaları. (Konsept görseldir, birebir panel dizilimini yansıtmaz.)")
        else:
            st.info("💡 'Kampus_Plani_Temiz' adlı görsel proje dizinine eklendiğinde burada sergilenecektir.")

        # --- HARİTA GÖRÜNÜMÜ ---
        st.markdown("### 🗺️ Kampüs Konumlandırması (Kuşbakışı ve 3B Görünüm)")
        binalar_df = pd.DataFrame(harita_verisi)
        google_satellite = pdk.Layer("TileLayer", data="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}", max_zoom=19, min_zoom=0)
        pin_layer = pdk.Layer(
            "ScatterplotLayer", data=binalar_df, get_position="[Boylam, Enlem]",
            get_fill_color=[255, 0, 0, 255], get_line_color=[255, 255, 255, 255],
            get_radius=18, get_line_width=3, stroked=True, pickable=True, auto_highlight=True
        )

        map_col1, map_col2 = st.columns(2)
        with map_col1:
            st.markdown("**Kuşbakışı (2B) Gerçek Uydu Yerleşim Planı**")
            view_2d = pdk.ViewState(latitude=39.921, longitude=41.233, zoom=14.5, pitch=0)
            r_2d = pdk.Deck(layers=[google_satellite, pin_layer], initial_view_state=view_2d, map_style=None, tooltip={"text": "📍 {Bina_Adi}\n{Kapasite_kWp} kWp"})
            st.pydeck_chart(r_2d, use_container_width=True)
        with map_col2:
            st.markdown("**Eğimli (3B) Uydu Arazi Görünümü**")
            view_3d = pdk.ViewState(latitude=39.921, longitude=41.233, zoom=14.5, pitch=55, bearing=-15)
            r_3d = pdk.Deck(layers=[google_satellite, pin_layer], initial_view_state=view_3d, map_style=None, tooltip={"text": "📍 {Bina_Adi}\n{Kapasite_kWp} kWp"})
            st.pydeck_chart(r_3d, use_container_width=True)

        st.divider()

        # --- ÇİFT GÖRSELLİ BİNA DETAYLARI ---
        st.markdown("### 🏢 Seçili Bina Detayları ve Görselleştirmeleri")
        st.info("Aşağıdaki sekmelere tıklayarak her binanın mimari fotoğrafını ve PVsyst yerleşim planını inceleyebilirsiniz.")

        if len(gecerli_bina_isimleri) > 0:
            sekmeler = st.tabs(gecerli_bina_isimleri)
            for i, bina_adi in enumerate(gecerli_bina_isimleri):
                with sekmeler[i]:
                    tab_col1, tab_col2 = st.columns([1, 3])
                    bina_bilgi = tum_binalar[bina_adi]
                    with tab_col1:
                        st.markdown(f"**📍 Bina:** {bina_adi}")
                        st.markdown(f"**⚡ Kapasite:** {bina_bilgi['kwp']:.2f} kWp")
                        st.markdown(f"**📏 Panel Sayısı:** {bina_bilgi['panel']} Adet")
                        st.markdown(f"**☀️ Yıllık Tahmini Üretim:** {bina_bilgi['kwp'] * 1616.45:,.0f} kWh")
                        st.markdown(f"**📝 Not:** {bina_bilgi['not']}")
                    with tab_col2:
                        img_col1, img_col2 = st.columns(2)
                        temiz_isim = bina_adi.replace(" ", "_")
                        render_yolu = resim_bul(temiz_isim)
                        pvsyst_yolu = resim_bul(f"{temiz_isim}_pvsyst")
                        with img_col1:
                            if render_yolu:
                                st.image(render_yolu, caption=f"{bina_adi} - Mimari Görünüm", use_container_width=True)
                            else:
                                st.caption(f"Mimari görsel bekleniyor (`{temiz_isim}.png` vb.)")
                        with img_col2:
                            if pvsyst_yolu:
                                st.image(pvsyst_yolu, caption=f"{bina_adi} - PVsyst Kuşbakışı Yerleşim", use_container_width=True)
                            else:
                                st.caption(f"PVsyst yerleşim planı bekleniyor (`{temiz_isim}_pvsyst.png` vb.)")

        st.divider()

        st.markdown("### 📋 ETÜ Kampüs Binaları Genel Envanteri")
        df_envanter = pd.DataFrame(tum_binalar).T.reset_index().rename(
            columns={"index": "Bina Adı", "uygun": "Kurulum", "kwp": "Kapasite (kWp)", "panel": "Panel", "lat": "Enlem", "lon": "Boylam", "not": "Gerekçe"}
        )
        df_html = df_envanter.copy()
        df_html["Kapasite (kWp)"] = df_html["Kapasite (kWp)"].apply(lambda x: f"{float(x):.2f}")
        df_html["Enlem"] = df_html["Enlem"].apply(lambda x: f"{float(x):.5f}")
        df_html["Boylam"] = df_html["Boylam"].apply(lambda x: f"{float(x):.5f}")
        st.markdown(df_html.to_html(index=False, escape=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

    else:
        st.info("Lütfen sol menüden analiz etmek istediğiniz en az 1 uygun bina seçin.")

# ==============================================================================
# 2. MÜHENDİSLİK EKONOMİSİ ANALİZ MODÜLÜ
# ==============================================================================
elif gorunum == "Mühendislik Ekonomisi":
    st.title("Mühendislik Ekonomisi Analiz Modülü")

    if res is None:
        st.warning("Lütfen sol menüden en az 1 uygun bina seçin.")
    else:
        st.success(
            f"Aktif Değerlendirme: {len(gecerli_bina_isimleri)} Bina ({gecerli_kapasite:,.2f} kWp) | "
            f"BESS: {bess_kapasite:,} kWh | İskonto: %{iskonto_yuzde:.1f} | "
            f"Vergi: %{vergi_yuzde} | Amortisman: {amort_secim}"
        )

        me_tab1, me_tab2, me_tab3, me_tab4, me_tab5 = st.tabs([
            "1. Denklik, NŞD, EDYK & NGD",
            "2. İVO & Artımlı İVO",
            "3. Geri Ödeme, BBN & Maliyet Eşitleme",
            "4. Amortisman & Vergi Sonrası İVO",
            "5. Yenileme Analizi (Vergi Öncesi / Sonrası)"
        ])

        # --- TAB 1: NAKİT AKIŞLARI DENKLİĞİ, ŞİMDİKİ DEĞER, YILLIK NAKİT AKIŞI, GELECEK DEĞER ---
        with me_tab1:
            st.markdown("### 📐 Şimdiki Değer, Yıllık Eşdeğer ve Gelecek Değer Analizleri")
            st.markdown(
                "Projenin 25 yıllık ekonomik ömrü boyunca ortaya çıkan nakit akışları; **Paranın Zaman Değeri (Nakit Akışları Denkliği)** "
                "ilkesiyle şimdiki zamana (NŞD), yıllık eşdeğer taksitlere (EDYK) ve proje sonu gelecek değerine (NGD) indirgenmiştir:"
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("GŞD (Gelirler Şimdiki Değeri)", f"{res['gsd']:,.0f} €")
            m2.metric("MŞD (Maliyetler Şimdiki Değeri)", f"{res['msd']:,.0f} €")
            m3.metric("NŞD = GŞD − MŞD", f"{res['nbd']:,.0f} €", "Kabul" if res["nbd"] > 0 else "-Red")
            m4.metric("NGD (25. Yıl Gelecek Değer)", f"{res['ngd']:,.0f} €")

            y1, y2, y3, y4 = st.columns(4)
            y1.metric("EDYG (Yıllık Eşdeğer Gelir)", f"{res['edyg']:,.0f} €/Yıl")
            y2.metric("EDYM (Yıllık Eşdeğer Maliyet)", f"{res['edym']:,.0f} €/Yıl")
            y3.metric("EDYK = EDYG − EDYM", f"{res['edyk']:,.0f} €/Yıl")
            y4.metric("LCOE (Birim Enerji Maliyeti)", f"{res['lcoe']:.4f} €/kWh")

            if res["nbd"] > 0:
                st.info(
                    f"**Ekonomik Değerlendirme ve Karar:** Seçili yatırım senaryosunda Gelirlerin Şimdiki Değeri "
                    f"(**{res['gsd']:,.0f} €**), Maliyetlerin Şimdiki Değerini (**{res['msd']:,.0f} €**) aşarak "
                    f"**+{res['nbd']:,.0f} €** pozitif Net Şimdiki Değer üretmektedir. Yıllık eşdeğer bazda proje, "
                    f"her yıl **{res['edyk']:,.0f} €/Yıl** net eşdeğer kazanç (EDYK > 0) sağlamakta olup birim elektrik "
                    f"üretim maliyeti (**{res['lcoe']:.4f} €/kWh**), şebeke alış tarifesinin (0,1200 €/kWh) belirgin biçimde altındadır. "
                    f"Her üç denklik ölçütü de (NŞD > 0, EDYK > 0, NGD > 0) yatırımın **kabul edilmesini** desteklemektedir."
                )
            else:
                st.warning(
                    f"**Ekonomik Değerlendirme ve Karar:** Seçili parametrelerle Maliyetlerin Şimdiki Değeri (**{res['msd']:,.0f} €**), "
                    f"Gelirlerin Şimdiki Değerinin (**{res['gsd']:,.0f} €**) üzerinde kalmaktadır (NŞD = **{res['nbd']:,.0f} €**, "
                    f"EDYK = **{res['edyk']:,.0f} €/Yıl**). Bu koşullarda yatırım ekonomik olarak uygun değildir."
                )

            st.markdown("#### NŞD – İskonto Oranı (i) Duyarlılık Eğrisi")
            oranlar = np.linspace(0.0, 0.25, 51)
            nsd_egrisi = [
                sum(cf / ((1.0 + r) ** t) for t, cf in enumerate(res["nakit_akislari"]))
                for r in oranlar
            ]
            fig_duy = go.Figure()
            fig_duy.add_trace(go.Scatter(
                x=oranlar * 100.0, y=nsd_egrisi, mode="lines",
                name="NŞD (i)", line=dict(color="#1F77B4", width=3)
            ))
            fig_duy.add_hline(y=0, line_dash="dash", line_color="red")
            fig_duy.add_vline(
                x=iskonto_yuzde, line_dash="dot", line_color="orange",
                annotation_text=f"Sermaye Maliyeti (%{iskonto_yuzde:.1f})"
            )
            if res["ivo"] is not None and 0 <= res["ivo"] <= 0.25:
                fig_duy.add_trace(go.Scatter(
                    x=[res["ivo"] * 100.0], y=[0], mode="markers+text",
                    marker=dict(color="green", size=12),
                    text=[f"İVO = %{res['ivo']*100:.2f}"], textposition="top right",
                    name="İç Verim Oranı (İVO)"
                ))
            fig_duy.update_layout(
                xaxis_title="İskonto / Faiz Oranı (%)", yaxis_title="Net Şimdiki Değer - NŞD (€)",
                height=360, margin=dict(t=30, b=10, l=10, r=10)
            )
            st.plotly_chart(fig_duy, use_container_width=True)

            st.markdown("#### 🏢 Bina Bazlı Ölçek Ekonomisi ve Geri Ödeme Karşılaştırması")
            st.caption("Sabit proje giderleri ve dinamik öz tüketim oranı nedeniyle her binanın tek başına kurulum fizibilitesi farklılaşır.")
            bina_kiyas = []
            for b_adi, b_bilgi in tum_binalar.items():
                if b_bilgi["uygun"] == "Evet":
                    rb = simulasyon_hesapla(
                        kwp=b_bilgi["kwp"], panels=b_bilgi["panel"],
                        bess_kwh=0, inv_yenileme_modu=inv_mod_kod,
                        iskonto=iskonto_orani, vergi_orani=vergi_orani, amortisman_yontemi=amort_kod
                    )
                    bina_kiyas.append({
                        "Bina": b_adi,
                        "Güç (kWp)": f"{b_bilgi['kwp']:.2f}",
                        "Özgül CAPEX (€/Wp)": f"{rb['ozgul_capex']:.2f}",
                        "Öz Tüketim (%)": f"%{rb['oztuketim_orani']:.1f}",
                        "NŞD (€)": f"{rb['nbd']:,.0f}",
                        "İVO (%)": f"%{rb['ivo']*100:.2f}" if rb["ivo"] is not None else "< %0",
                        "İskontolu GÖS": f"{rb['gos_isk']:.1f} Yıl" if rb["gos_isk"] is not None else "> 25 Yıl"
                    })
            st.markdown(pd.DataFrame(bina_kiyas).to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)
            st.caption(
                "Yorum: Konukevi (29,58 kWp) gibi küçük ölçekli bir çatının tek başına kurulması durumunda etüt, ruhsat, SCADA ve 125 kW invertör "
                "kademesi gibi sabit giderler birim maliyeti yükselterek tekil fizibiliteyi düşürmektedir; ancak bu binaların kampüs geneli "
                "bütünleşik projeye dahil edilmesi ölçek ekonomisi sayesinde toplam sistem kârlılığını destekler."
            )

        # --- TAB 2: İVO VE ARTIMLI İVO (ΔİVO) ANALİZİ ---
        with me_tab2:
            st.markdown("### 📈 İç Verim Oranı (İVO) ve Artımlı İç Verim Oranı (ΔİVO) Analizi")
            st.markdown(
                "Farklı ilk yatırım tutarlarına sahip alternatifler yalnızca tekil İVO değerlerine göre sıralandığında NŞD ölçütüyle çelişki "
                "doğabilir. Bu nedenle ek yatırımın verimliliği, alternatifler arasındaki fark nakit akışları üzerinden hesaplanan "
                "**Artımlı İç Verim Oranı (ΔİVO)** ile Sermaye Maliyeti (SM) karşılaştırılarak değerlendirilir (`ΔİVO ≥ SM` ise büyük yatırım seçilir)."
            )

            if bess_kapasite > 0:
                alt_kucuk_ad = f"Alternatif A: Bataryasız ({gecerli_kapasite:,.0f} kWp)"
                alt_buyuk_ad = f"Alternatif B: Bataryalı (+{bess_kapasite:,} kWh BESS)"
                alt_a = simulasyon_hesapla(
                    kwp=gecerli_kapasite, panels=toplam_panel, bess_kwh=0,
                    inv_yenileme_modu=inv_mod_kod, iskonto=iskonto_orani, vergi_orani=vergi_orani, amortisman_yontemi=amort_kod
                )
                alt_b = res
            elif oran < 0.999:
                alt_kucuk_ad = f"Alternatif A: Seçili Kısmi Sistem ({gecerli_kapasite:,.0f} kWp)"
                alt_buyuk_ad = f"Alternatif B: Tam Kampüs ({CAP_FULL:,.0f} kWp)"
                alt_a = res
                alt_b = simulasyon_hesapla(
                    kwp=CAP_FULL, panels=PANEL_FULL, bess_kwh=0,
                    inv_yenileme_modu=inv_mod_kod, iskonto=iskonto_orani, vergi_orani=vergi_orani, amortisman_yontemi=amort_kod
                )
            else:
                faz1_kwp = 423.40 + 276.08 + 298.70
                faz1_pan = 730 + 476 + 515
                alt_kucuk_ad = f"Alternatif A: 1. Faz 3 Büyük Bina ({faz1_kwp:,.0f} kWp)"
                alt_buyuk_ad = f"Alternatif B: Tam Kampüs 11 Bina ({CAP_FULL:,.0f} kWp)"
                alt_a = simulasyon_hesapla(
                    kwp=faz1_kwp, panels=faz1_pan, bess_kwh=0,
                    inv_yenileme_modu=inv_mod_kod, iskonto=iskonto_orani, vergi_orani=vergi_orani, amortisman_yontemi=amort_kod
                )
                alt_b = res

            fark_na = [b - a for a, b in zip(alt_a["nakit_akislari"], alt_b["nakit_akislari"])]
            delta_ivo = ivo_hesapla(fark_na)
            delta_nbd = alt_b["nbd"] - alt_a["nbd"]
            ek_yatirim = alt_b["capex_toplam"] - alt_a["capex_toplam"]

            k1, k2, k3 = st.columns(3)
            k1.metric("Ek Yatırım (B − A)", f"{ek_yatirim:,.0f} €")
            k2.metric("Artımlı NŞD (ΔNŞD)", f"{delta_nbd:+,.0f} €")
            if delta_ivo is not None:
                k3.metric("Artımlı İVO (ΔİVO)", f"%{delta_ivo*100:.2f}", f"SM: %{iskonto_yuzde:.1f}")
            else:
                k3.metric("Artımlı İVO (ΔİVO)", "Negatif (< %0)", f"SM: %{iskonto_yuzde:.1f}")

            df_artimli = pd.DataFrame([
                {
                    "Alternatif": alt_kucuk_ad,
                    "İlk Yatırım (€)": f"{alt_a['capex_toplam']:,.0f}",
                    "NŞD (€)": f"{alt_a['nbd']:,.0f}",
                    "EDYK (€/Yıl)": f"{alt_a['edyk']:,.0f}",
                    "Tekil İVO (%)": f"%{alt_a['ivo']*100:.2f}" if alt_a["ivo"] is not None else "< %0"
                },
                {
                    "Alternatif": alt_buyuk_ad,
                    "İlk Yatırım (€)": f"{alt_b['capex_toplam']:,.0f}",
                    "NŞD (€)": f"{alt_b['nbd']:,.0f}",
                    "EDYK (€/Yıl)": f"{alt_b['edyk']:,.0f}",
                    "Tekil İVO (%)": f"%{alt_b['ivo']*100:.2f}" if alt_b["ivo"] is not None else "< %0"
                },
                {
                    "Alternatif": "FARK (B − A)",
                    "İlk Yatırım (€)": f"{ek_yatirim:+,.0f}",
                    "NŞD (€)": f"{delta_nbd:+,.0f}",
                    "EDYK (€/Yıl)": f"{alt_b['edyk'] - alt_a['edyk']:+,.0f}",
                    "Tekil İVO (%)": f"ΔİVO = %{delta_ivo*100:.2f}" if delta_ivo is not None else "ΔİVO < %0"
                }
            ])
            st.markdown(df_artimli.to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

            ivo_a_txt = f"%{alt_a['ivo']*100:.2f}" if alt_a["ivo"] is not None else "< %0"
            ivo_b_txt = f"%{alt_b['ivo']*100:.2f}" if alt_b["ivo"] is not None else "< %0"
            if delta_ivo is not None and delta_ivo >= iskonto_orani:
                st.success(
                    f"**Karar ve Değerlendirme (ΔİVO ≥ SM):** Küçük maliyetli **{alt_kucuk_ad}** daha yüksek tekil İVO ({ivo_a_txt} vs. {ivo_b_txt}) "
                    f"gösterse dahi, ilave **{ek_yatirim:,.0f} €** tutarındaki yatırımın getiri oranı **ΔİVO = %{delta_ivo*100:.2f}** olup "
                    f"sermaye maliyetini (**%{iskonto_yuzde:.1f}**) aşmaktadır. Bu durum ilave **+{delta_nbd:,.0f} €** NŞD yarattığı için "
                    f"ekonomik açıdan büyük maliyetli **{alt_buyuk_ad}** tercih edilmelidir."
                )
            else:
                divo_txt = f"%{delta_ivo*100:.2f}" if delta_ivo is not None else "< %0"
                st.warning(
                    f"**Karar ve Değerlendirme (ΔİVO < SM):** İlave **{ek_yatirim:,.0f} €** yatırımın artımlı verim oranı "
                    f"(**ΔİVO = {divo_txt}**), sermaye maliyeti olan **%{iskonto_yuzde:.1f}** eşiğinin altında kalmakta ve "
                    f"NŞD'yi **{delta_nbd:,.0f} €** azaltmaktadır. Dolayısıyla ek yatırım ekonomik olarak haklı çıkarılamaz; "
                    f"küçük maliyetli **{alt_kucuk_ad}** seçilmelidir."
                )

        # --- TAB 3: GERİ ÖDEME, BAŞABAŞ NOKTASI (BBN) VE MALİYET EŞİTLEME ---
        with me_tab3:
            st.markdown("### ⚖️ Geri Ödeme Devresi, Başabaş Noktası (BBN) ve Maliyet Eşitleme Analizi")

            g1, g2, g3 = st.columns(3)
            g1.metric("Basit (İskontosuz) GÖS", f"{res['gos_basit']:.2f} Yıl" if res["gos_basit"] else "> 25 Yıl")
            g2.metric("İskontolu GÖS (PVsyst)", f"{res['gos_isk']:.2f} Yıl" if res["gos_isk"] else "> 25 Yıl")
            fark_gos = (res["gos_isk"] - res["gos_basit"]) if (res["gos_isk"] and res["gos_basit"]) else 0.0
            g3.metric("Paranın Zaman Değeri Farkı", f"+{fark_gos:.2f} Yıl")

            if res["gos_isk"] is not None and res["gos_basit"] is not None:
                st.info(
                    f"**Geri Ödeme Değerlendirmesi:** Paranın zaman değeri ihmal edildiğinde yatırım kendini **{res['gos_basit']:.2f} yılda** "
                    f"geri öderken, %{iskonto_yuzde:.1f} sermaye maliyeti dikkate alındığında iskontolu geri ödeme süresi **{res['gos_isk']:.2f} yıla** "
                    f"çıkmaktadır (+{fark_gos:.2f} yıl fark). Geri ödeme süresi 25 yıllık tesis ömrünün ilk üçte birlik diliminde tamamlandığından "
                    f"kalan ~{25.0 - res['gos_isk']:.1f} yıl boyunca tesis net değer üretmeye devam eder."
                )

            st.divider()

            st.markdown("#### Başabaş Noktası (BBN) Analizi — $q_{BBN} = S / (p - d)$")
            capex_yillik = res["capex_toplam"] * faktor_a_p(iskonto_orani, 25)
            opex_edym = max(0.0, res["edym"] - capex_yillik)
            sabit_pay = res["opex_sabit"] / res["opex_y1"] if res["opex_y1"] > 0 else 0.0
            ort_uretim_25 = res["uretim_y1"] * float(np.mean([(1.0 - 0.004) ** (t - 1) for t in range(1, 26)]))
            s_sabit = capex_yillik + opex_edym * sabit_pay
            d_degisken = (opex_edym * (1.0 - sabit_pay)) / ort_uretim_25 if ort_uretim_25 > 0 else 0.0
            p_birim = res["edyg"] / ort_uretim_25 if ort_uretim_25 > 0 else 0.08

            q_bbn = s_sabit / (p_birim - d_degisken) if (p_birim > d_degisken) else 0.0
            r_bbn = q_bbn * p_birim
            emniyet_marji = ((ort_uretim_25 - q_bbn) / ort_uretim_25 * 100.0) if ort_uretim_25 > 0 else 0.0

            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Yıllık Sabit Maliyet (S)", f"{s_sabit:,.0f} €/Yıl")
            b2.metric("Başabaş Üretimi (q_BBN)", f"{q_bbn/1000:,.0f} MWh/Yıl")
            b3.metric("Başabaş Geliri (R_BBN)", f"{r_bbn:,.0f} €/Yıl")
            b4.metric("Emniyet Marjı", f"%{emniyet_marji:.1f}", "Kârlı Bölge" if emniyet_marji > 0 else "-Zarar")

            q_eks = np.linspace(0, max(ort_uretim_25 * 1.25, q_bbn * 1.25), 50)
            tm_eks = s_sabit + d_degisken * q_eks
            tg_eks = p_birim * q_eks

            fig_bbn = go.Figure()
            fig_bbn.add_trace(go.Scatter(x=q_eks / 1000.0, y=tg_eks, mode="lines", name="Toplam Gelir (TG)", line=dict(color="green", width=3)))
            fig_bbn.add_trace(go.Scatter(x=q_eks / 1000.0, y=tm_eks, mode="lines", name="Toplam Maliyet (TM)", line=dict(color="red", width=3)))
            fig_bbn.add_trace(go.Scatter(
                x=[q_bbn / 1000.0], y=[r_bbn], mode="markers+text",
                marker=dict(color="gold", size=12), text=[f"BBN ({q_bbn/1000:,.0f} MWh)"], textposition="top left", name="BBN"
            ))
            fig_bbn.add_vline(
                x=ort_uretim_25 / 1000.0, line_dash="dot", line_color="cyan",
                annotation_text=f"Planlanan Üretim ({ort_uretim_25/1000:,.0f} MWh)"
            )
            fig_bbn.update_layout(
                title="Başabaş Noktası (BBN) Grafiği", xaxis_title="Yıllık Enerji Üretimi (MWh)",
                yaxis_title="Yıllık Tutar (€/Yıl)", height=350, margin=dict(t=40, b=10, l=10, r=10)
            )
            st.plotly_chart(fig_bbn, use_container_width=True)

            if emniyet_marji > 0:
                st.success(
                    f"**Başabaş Değerlendirmesi:** Santralin toplam yıllık maliyetlerini (EDYM = {res['edym']:,.0f} €/Yıl) sıfır kârla "
                    f"karşılayabilmesi için yılda en az **{q_bbn/1000:,.0f} MWh** enerji üretmesi yeterlidir. Planlanan 25 yıllık ortalama üretim "
                    f"(**{ort_uretim_25/1000:,.0f} MWh/Yıl**) bu eşiğin çok üzerinde olup, olumsuz hava/ışınım veya kar örtüsü kaynaklı üretim "
                    f"düşüşlerine karşı **%{emniyet_marji:.1f}** oranında yüksek bir emniyet marjı sunmaktadır."
                )
            else:
                st.warning(
                    f"**Başabaş Değerlendirmesi:** Planlanan ortalama üretim ({ort_uretim_25/1000:,.0f} MWh/Yıl), başabaş eşiği olan "
                    f"{q_bbn/1000:,.0f} MWh/Yıl değerinin altında kaldığından proje zarar bölgesindedir."
                )

            st.markdown("#### Maliyet Eşitleme Analizi: Mevcut Durum (Şebeke) vs. GES Kurma")
            yillar_me = list(range(0, 26))
            sebeke_kum = [0.0]
            ges_kum = [res["capex_toplam"]]
            s_acc = 0.0
            g_acc = res["capex_toplam"]
            for yil in range(1, 26):
                fatura_y = res["esolar_y1"] * 0.12 * ((1.0 - 0.004) ** (yil - 1)) * ((1.0 + 0.02) ** (yil - 1))
                s_acc += fatura_y / ((1.0 + iskonto_orani) ** yil)
                row_y = res["tablo"].iloc[yil]
                net_ges_cikis = (row_y["İşletme Gideri"] + row_y["Vergiler"] - row_y["Elektrik Satışı"]) / ((1.0 + iskonto_orani) ** yil)
                g_acc += net_ges_cikis
                sebeke_kum.append(s_acc)
                ges_kum.append(g_acc)

            fig_me = go.Figure()
            fig_me.add_trace(go.Scatter(x=yillar_me, y=sebeke_kum, mode="lines+markers", name="Alternatif 1: Şebekeden Alma (Fatura Şimdiki Değeri)", line=dict(color="crimson", width=3)))
            fig_me.add_trace(go.Scatter(x=yillar_me, y=ges_kum, mode="lines+markers", name="Alternatif 2: GES Net Maliyeti (CAPEX+OPEX+Vergi−Satış)", line=dict(color="mediumseagreen", width=3)))
            fig_me.update_layout(
                title="Maliyet Eşitleme Grafiği (İskontolu Kümülatif Maliyet Karşılaştırması)",
                xaxis_title="Yıl", yaxis_title="İskontolu Kümülatif Maliyet (€)", height=340, margin=dict(t=40, b=10, l=10, r=10)
            )
            st.plotly_chart(fig_me, use_container_width=True)

            fark_me_25 = sebeke_kum[-1] - ges_kum[-1]
            st.caption(
                f"Maliyet Eşitleme Yorumu: İki eğrinin kesişim noktası iskontolu geri ödeme yılına karşılık gelir. "
                f"25 yıl sonunda GES alternatifi, enerjinin şebekeden satın alınmaya devam edilmesine kıyasla bugünkü değerle "
                f"**{fark_me_25:,.0f} €** net maliyet avantajı sağlamaktadır."
            )

        # --- TAB 4: YIPRANMA, AMORTİSMAN VE VERGİ SONRASI İVO ---
        with me_tab4:
            st.markdown("### 📉 Amortisman Yöntemleri ve Vergi Sonrası İç Verim Oranı (İVO) Analizi")
            st.markdown(
                "Vergi Usul Kanunu (VUK 439 Sıra No'lu Tebliğ) uyarınca güneş enerjisi santrallerinin yasal amortisman ömrü **10 yıl**, "
                "hurda değeri **0 €** olarak uygulanır. Aşağıda **Doğrusal (DA)**, **Yıllar Toplamına Ayrıştırılan (YTAA)** ve "
                "**Çift Azalan Bakiyelerden Doğrusala Dönüşen Karma (VUK)** amortisman yöntemleri ile vergi sonrası nakit akışı ve "
                "İVO üzerindeki etkileri analiz edilmiştir."
            )

            da_p, da_dd = amortisman_programi(res["capex_toplam"], 10, "Doğrusal (DA)")
            ytaa_p, ytaa_dd = amortisman_programi(res["capex_toplam"], 10, "YTAA")
            karma_p, karma_dd = amortisman_programi(res["capex_toplam"], 10, "Karma")

            gsd_da = sum(p / ((1.0 + iskonto_orani) ** (t + 1)) for t, p in enumerate(da_p))
            gsd_ytaa = sum(p / ((1.0 + iskonto_orani) ** (t + 1)) for t, p in enumerate(ytaa_p))
            gsd_karma = sum(p / ((1.0 + iskonto_orani) ** (t + 1)) for t, p in enumerate(karma_p))

            a1, a2, a3 = st.columns(3)
            a1.metric("GŞD — Doğrusal (DA)", f"{gsd_da:,.0f} €", "VUK Standart")
            a2.metric("GŞD — YTAA", f"{gsd_ytaa:,.0f} €", f"+{gsd_ytaa - gsd_da:,.0f} € (Teorik En Yüksek)")
            a3.metric("GŞD — Karma (ÇABA→DA)", f"{gsd_karma:,.0f} €", f"+{gsd_karma - gsd_da:,.0f} € (VUK En Avantajlı)")

            st.info(
                f"**Amortisman Seçimi Değerlendirmesi:** Her üç yöntem de 10 yıl sonunda aynı toplam amortisman matrahını "
                f"(**{res['capex_toplam']:,.0f} €**) giderleştirir; ancak paranın zaman değeri (%{iskonto_yuzde:.1f}) dikkate alındığında "
                f"ilk yıllarda daha yüksek pay ayıran yöntemler vergi ödemelerini öteleyerek daha yüksek şimdiki değer üretir. "
                f"Sıralama **GŞD(YTAA) = {gsd_ytaa:,.0f} € > GŞD(Karma) = {gsd_karma:,.0f} € > GŞD(DA) = {gsd_da:,.0f} €** şeklindedir. "
                f"Türkiye VUK mevzuatında YTAA uygulanmadığından, vergiye tabi bir işletme için yasal olarak **en avantajlı yöntem Karma (ÇABA→DA)** yöntemidir."
            )

            fig_dd = go.Figure()
            y_am = list(range(0, 11))
            fig_dd.add_trace(go.Scatter(x=y_am, y=[res["capex_toplam"]] + da_dd, mode="lines+markers", name="Doğrusal (DA)"))
            fig_dd.add_trace(go.Scatter(x=y_am, y=[res["capex_toplam"]] + ytaa_dd, mode="lines+markers", name="YTAA"))
            fig_dd.add_trace(go.Scatter(x=y_am, y=[res["capex_toplam"]] + karma_dd, mode="lines+markers", name="Karma (ÇABA → DA)"))
            fig_dd.update_layout(
                title="Amortisman Yöntemlerine Göre Defter Değeri Eğrileri (10 Yıl)",
                xaxis_title="Yıl", yaxis_title="Defter Değeri (€)", height=330, margin=dict(t=40, b=10, l=10, r=10)
            )
            st.plotly_chart(fig_dd, use_container_width=True)

            df_am = pd.DataFrame({
                "Yıl": list(range(1, 11)),
                "DA Payı (€)": [f"{x:,.0f}" for x in da_p],
                "YTAA Payı (€)": [f"{x:,.0f}" for x in ytaa_p],
                "Karma (ÇABA→DA) Payı (€)": [f"{x:,.0f}" for x in karma_p],
                "İskonto Faktörü (P/F)": [f"{1/((1+iskonto_orani)**t):.4f}" for t in range(1, 11)],
                "Karma Defter Değeri (€)": [f"{x:,.0f}" for x in karma_dd],
            })
            st.markdown(df_am.to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

            st.divider()

            # --- VERGİ SONRASI NAKİT AKIŞI VE VERGİ SONRASI İVO ANALİZİ ---
            st.markdown("### 🏛️ Vergi Öncesi vs. Vergi Sonrası İç Verim Oranı (İVO) ve Vergi Kalkanı")

            ref_vergi_yuzde = vergi_yuzde if vergi_yuzde > 0 else 25
            ref_vergi_orani = ref_vergi_yuzde / 100.0
            if vergi_yuzde == 0:
                st.caption(
                    "Not: Sol paneldeki aktif kurumlar vergisi oranı %0 (Kamu / ETÜ bütçesi — vergi muafiyeti) seçilidir. "
                    "Aşağıdaki vergi sonrası analizde, projenin Yap-İşlet-Devret (YİD), ESCO veya İktisadi İşletme modeliyle yürütülmesi "
                    "halini göstermek üzere Türkiye standart Kurumlar Vergisi oranı (**%25**, KVK Md. 32) referans alınmıştır. "
                    "Farklı vergi oranlarını test etmek için sol paneldeki **Kurumlar Vergisi Oranı (%)** kaydırıcısını kullanabilirsiniz."
                )

            r_vo = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kapasite, bess_birim_cost, inv_mod_kod, iskonto_orani, 0.0, amort_kod)
            r_vs = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kapasite, bess_birim_cost, inv_mod_kod, iskonto_orani, ref_vergi_orani, amort_kod)

            ivo_vo_y = r_vo["ivo"] * 100.0 if r_vo["ivo"] is not None else None
            ivo_vs_y = r_vs["ivo"] * 100.0 if r_vs["ivo"] is not None else None
            puan_dusus = (ivo_vo_y - ivo_vs_y) if (ivo_vo_y is not None and ivo_vs_y is not None) else 0.0

            v1, v2, v3, v4 = st.columns(4)
            v1.metric("Vergi Öncesi İVO (%0)", f"%{ivo_vo_y:.2f}" if ivo_vo_y is not None else "< %0")
            v2.metric(f"Vergi Sonrası İVO (%{ref_vergi_yuzde})", f"%{ivo_vs_y:.2f}" if ivo_vs_y is not None else "< %0", f"-{puan_dusus:.2f} puan")
            v3.metric("Amortisman Vergi Kalkanı (Nominal)", f"{r_vs['vergi_kalkani_top']:,.0f} €", f"{amort_secim}")
            v4.metric("Vergi Kalkanı Şimdiki Değeri", f"{r_vs['vergi_kalkani_pv']:,.0f} €", f"i = %{iskonto_yuzde:.1f}")

            if ivo_vo_y is not None and ivo_vs_y is not None:
                if ivo_vo_y >= iskonto_yuzde and ivo_vs_y < iskonto_yuzde:
                    st.error(
                        f"**Kritik Karar Uyarısı:** Vergi öncesi iç verim oranı (**%{ivo_vo_y:.2f}**) sermaye maliyeti olan **%{iskonto_yuzde:.1f}** "
                        f"üzerinde kalarak projeyi kârlı gösterse de, **%{ref_vergi_yuzde}** kurumlar vergisi hesaba katıldığında vergi sonrası İVO "
                        f"**%{ivo_vs_y:.2f}** seviyesine gerileyerek beklenen kârlılık sınırının altına düşmektedir. Vergiye tabi bir işletme için "
                        f"bu koşullarda yatırımın **reddedilmesi** gerekir; bu sonuç, ekonomik analizlerde verginin dahil edilmesinin önemini göstermektedir."
                    )
                elif ivo_vs_y >= iskonto_yuzde:
                    st.success(
                        f"**Vergi Sonrası İVO Değerlendirmesi:** %{ref_vergi_yuzde} kurumlar vergisi ve **{amort_secim}** amortisman indirimi sonrası "
                        f"iç verim oranı **%{ivo_vo_y:.2f}**'den **%{ivo_vs_y:.2f}**'ye (-{puan_dusus:.2f} puan) gerilemektedir. "
                        f"Bununla birlikte, 10 yıllık amortisman gideri projeye bugünkü değerle **{r_vs['vergi_kalkani_pv']:,.0f} €** vergi kalkanı "
                        f"sağlamakta ve vergi sonrası İVO (%{ivo_vs_y:.2f}) sermaye maliyeti eşiğinin (%{iskonto_yuzde:.1f}) üzerinde kalarak "
                        f"yatırımın özel sektör/YİD modelinde de **ekonomik olarak kabul edilebilir** olduğunu kanıtlamaktadır."
                    )
                else:
                    st.warning(
                        f"**Vergi Sonrası İVO Değerlendirmesi:** Hem vergi öncesi (**%{ivo_vo_y:.2f}**) hem de vergi sonrası (**%{ivo_vs_y:.2f}**) "
                        f"iç verim oranları sermaye maliyetinin (%{iskonto_yuzde:.1f}) altında kalmaktadır; yatırım mevcut parametrelerle reddedilmelidir."
                    )

            oran_eksen = np.linspace(0.0, 0.25, 51)
            nsd_vo_egri = [sum(cf / ((1.0 + r) ** t) for t, cf in enumerate(r_vo["nakit_akislari"])) for r in oran_eksen]
            nsd_vs_egri = [sum(cf / ((1.0 + r) ** t) for t, cf in enumerate(r_vs["nakit_akislari"])) for r in oran_eksen]

            fig_vs_ivo = go.Figure()
            fig_vs_ivo.add_trace(go.Scatter(x=oran_eksen * 100.0, y=nsd_vo_egri, mode="lines", name="Vergi Öncesi NŞD (Kamu %0)", line=dict(color="mediumseagreen", width=3)))
            fig_vs_ivo.add_trace(go.Scatter(x=oran_eksen * 100.0, y=nsd_vs_egri, mode="lines", name=f"Vergi Sonrası NŞD (%{ref_vergi_yuzde} Vergi — {amort_secim})", line=dict(color="darkorange", width=3)))
            fig_vs_ivo.add_hline(y=0, line_dash="dash", line_color="red")
            fig_vs_ivo.add_vline(x=iskonto_yuzde, line_dash="dot", line_color="gray", annotation_text=f"SM (%{iskonto_yuzde:.1f})")
            if ivo_vo_y is not None and 0 <= ivo_vo_y <= 25:
                fig_vs_ivo.add_trace(go.Scatter(x=[ivo_vo_y], y=[0], mode="markers+text", marker=dict(color="mediumseagreen", size=11), text=[f"İVO_VÖ: %{ivo_vo_y:.2f}"], textposition="top right", showlegend=False))
            if ivo_vs_y is not None and 0 <= ivo_vs_y <= 25:
                fig_vs_ivo.add_trace(go.Scatter(x=[ivo_vs_y], y=[0], mode="markers+text", marker=dict(color="darkorange", size=11), text=[f"İVO_VS: %{ivo_vs_y:.2f}"], textposition="bottom left", showlegend=False))
            fig_vs_ivo.update_layout(
                title=f"Vergi Öncesi vs. Vergi Sonrası NŞD(i) Eğrisi ve İVO Kayması (%{ref_vergi_yuzde} Vergi)",
                xaxis_title="İskonto Oranı (%)", yaxis_title="Net Şimdiki Değer - NŞD (€)",
                height=360, margin=dict(t=45, b=10, l=10, r=10)
            )
            st.plotly_chart(fig_vs_ivo, use_container_width=True)

            st.markdown(f"#### Vergi Sonrası Nakit Akışı Hesaplama Tablosu (%{ref_vergi_yuzde} Kurumlar Vergisi — {amort_secim})")
            st.caption("Hesaplama akışı: (3) Vergiye Tabi Gelir = (1) − (2) [önceki yıl zarar mahsubu dahil] | (4) Kurumlar Vergisi = Vergi Oranı × (3) | (5) Vergi Sonrası N.A. = (1) − (4)")
            df_vs_5 = r_vs["tablo"][[
                "Yıl", "Vergi Öncesi N.A.", "Amortisman Payı", "Vergiye Tabi Gelir", "Vergiler", "Yıllık Net Nakit Akışı"
            ]].copy()
            df_vs_5.columns = [
                "Yıl", "(1) Vergi Öncesi N.A. (€)", "(2) Amortisman (€)",
                "(3) Vergiye Tabi Gelir (€)", f"(4) Kurumlar Vergisi %{ref_vergi_yuzde} (€)", "(5) Vergi Sonrası N.A. (€)"
            ]
            df_vs_5_html = df_vs_5.copy()
            for col in df_vs_5_html.columns:
                if col == "Yıl":
                    df_vs_5_html[col] = df_vs_5_html[col].astype(int).astype(str)
                else:
                    df_vs_5_html[col] = df_vs_5_html[col].apply(lambda x: f"{x:,.0f}")
            st.markdown(df_vs_5_html.to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

            st.divider()
            st.markdown(f"#### Senaryo Karşılaştırma Özeti: Kamu (%0) vs. Özel Sektör / YİD (%{ref_vergi_yuzde})")
            r_ozel_da = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kapasite, bess_birim_cost, inv_mod_kod, iskonto_orani, ref_vergi_orani, "Doğrusal (DA)")
            r_ozel_karma = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kapasite, bess_birim_cost, inv_mod_kod, iskonto_orani, ref_vergi_orani, "Karma")
            r_ozel_ytaa = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kapasite, bess_birim_cost, inv_mod_kod, iskonto_orani, ref_vergi_orani, "YTAA")

            df_vergi = pd.DataFrame([
                {
                    "Senaryo": "Kamu / ETÜ (%0 Kurumlar Vergisi)",
                    "NŞD (€)": f"{r_vo['nbd']:,.0f}",
                    "İVO (%)": f"%{r_vo['ivo']*100:.2f}" if r_vo["ivo"] else "< %0",
                    "İskontolu GÖS": f"{r_vo['gos_isk']:.1f} Yıl" if r_vo["gos_isk"] else "> 25 Yıl",
                    "Toplam Ödenen Vergi (€)": "0"
                },
                {
                    "Senaryo": f"Ticari / YİD (%{ref_vergi_yuzde} Vergi — Doğrusal DA)",
                    "NŞD (€)": f"{r_ozel_da['nbd']:,.0f}",
                    "İVO (%)": f"%{r_ozel_da['ivo']*100:.2f}" if r_ozel_da["ivo"] else "< %0",
                    "İskontolu GÖS": f"{r_ozel_da['gos_isk']:.1f} Yıl" if r_ozel_da["gos_isk"] else "> 25 Yıl",
                    "Toplam Ödenen Vergi (€)": f"{r_ozel_da['tablo']['Vergiler'].sum():,.0f}"
                },
                {
                    "Senaryo": f"Ticari / YİD (%{ref_vergi_yuzde} Vergi — Karma ÇABA→DA, VUK)",
                    "NŞD (€)": f"{r_ozel_karma['nbd']:,.0f}",
                    "İVO (%)": f"%{r_ozel_karma['ivo']*100:.2f}" if r_ozel_karma["ivo"] else "< %0",
                    "İskontolu GÖS": f"{r_ozel_karma['gos_isk']:.1f} Yıl" if r_ozel_karma["gos_isk"] else "> 25 Yıl",
                    "Toplam Ödenen Vergi (€)": f"{r_ozel_karma['tablo']['Vergiler'].sum():,.0f}"
                },
                {
                    "Senaryo": f"Ticari / YİD (%{ref_vergi_yuzde} Vergi — YTAA, Teorik)",
                    "NŞD (€)": f"{r_ozel_ytaa['nbd']:,.0f}",
                    "İVO (%)": f"%{r_ozel_ytaa['ivo']*100:.2f}" if r_ozel_ytaa["ivo"] else "< %0",
                    "İskontolu GÖS": f"{r_ozel_ytaa['gos_isk']:.1f} Yıl" if r_ozel_ytaa["gos_isk"] else "> 25 Yıl",
                    "Toplam Ödenen Vergi (€)": f"{r_ozel_ytaa['tablo']['Vergiler'].sum():,.0f}"
                }
            ])
            st.markdown(df_vergi.to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

        # --- TAB 5: YENİLEME ANALİZİ (EKONOMİK ÖMÜR + VERGİ ÖNCESİ / SONRASI YENİLEME KARARI) ---
        with me_tab5:
            st.markdown("### 🔄 İnvertör Yenileme Analizi (Ekonomik Ömür ve Vergi Etkisi)")
            st.markdown(
                f"Fotovoltaik panellerin ekonomik ömrü 25 yıl iken, dizi invertörlerinin (`Sunny Tripower 125`, "
                f"**{inv_sayisi} adet**, toplam ekipman bedeli **{res['capex_inv_ekipman']:,.0f} €**) tipik teknik/ekonomik ömrü **10–12 yıldır**. "
                f"Aşağıda önce invertör grubunun marjinal maliyetine dayalı optimum yenileme zamanı, ardından vergi öncesi ve vergi sonrası "
                f"yenileme kararı (ΔİVO ve EDYM tutarlılığı) analiz edilmiştir."
            )

            inv_p = res["capex_inv_ekipman"]
            aday_edym = inv_p * faktor_a_p(iskonto_orani, 12) + (inv_p * 0.0193)  # %1.5 önleyici bakım + %0.43 VC2 sigorta payı

            yillar_yen = list(range(9, 16))
            eski_marjinal = []
            for y in yillar_yen:
                ariza_ve_kayip = inv_p * (0.045 * (1.32 ** (y - 9)))
                hurda_onceki = max(0.0, inv_p * (0.18 - 0.03 * (y - 9)))
                hurda_sonraki = max(0.0, inv_p * (0.18 - 0.03 * (y - 8)))
                amort_kaybi = hurda_onceki - hurda_sonraki
                serm_maliyeti = hurda_onceki * iskonto_orani
                eski_marjinal.append(ariza_ve_kayip + amort_kaybi + serm_maliyeti)

            asim_yili = next((y for y, m in zip(yillar_yen, eski_marjinal) if m > aday_edym), 13)
            yenileme_sonu = asim_yili - 1

            yc1, yc2, yc3 = st.columns(3)
            yc1.metric("Aday İnvertör Yatırımı", f"{inv_p:,.0f} € ({inv_sayisi} Adet)")
            yc2.metric("Aday İnvertör Min. EDYM", f"{aday_edym:,.0f} €/Yıl")
            yc3.metric("Optimum Yenileme Zamanı", f"{yenileme_sonu}. Yıl Sonu", f"{asim_yili}. yılda marjinal maliyet > EDYM")

            fig_yen = go.Figure()
            fig_yen.add_trace(go.Scatter(
                x=yillar_yen, y=eski_marjinal, mode="lines+markers",
                name="Eski İnvertör Yıllık Marjinal Maliyeti (€)", line=dict(color="crimson", width=3)
            ))
            fig_yen.add_hline(
                y=aday_edym, line_dash="dash", line_color="mediumseagreen",
                annotation_text=f"Yeni (Aday) İnvertör En Küçük EDYM ({aday_edym:,.0f} €/Yıl)"
            )
            fig_yen.update_layout(
                title="Yenileme Karar Grafiği: Eski İnvertör Marjinal Maliyeti vs. Yeni İnvertör EDYM",
                xaxis_title="İşletme Yılı", yaxis_title="Yıllık Maliyet (€/Yıl)", height=340, margin=dict(t=40, b=10, l=10, r=10)
            )
            st.plotly_chart(fig_yen, use_container_width=True)

            st.info(
                f"**Ekonomik Ömür Yorumu:** Eski invertör grubunun yıllık marjinal maliyeti {yenileme_sonu}. yıla kadar aday invertörün "
                f"en küçük EDYM değerinin (**{aday_edym:,.0f} €/Yıl**) altında kalmakta; **{asim_yili}. yıldan itibaren** artan arıza/kesinti "
                f"maliyetleri nedeniyle bu sınırı aşmaktadır. Bu nedenle invertörlerin **{yenileme_sonu}. yıl sonunda** yenilenmesi "
                f"en ekonomik stratejidir."
            )

            st.divider()

            # --- VERGİ ÖNCESİ VE VERGİ SONRASI YENİLEME KARARI (MEVCUT TUTMA VS. YENİLEME) ---
            st.markdown("#### 🧾 Mevcut İnvertörü Elde Tutma vs. Aday İnvertörle Yenileme (Vergi Öncesi & Vergi Sonrası)")
            st.caption(
                "Aşağıdaki parametrik model; seçili sistemin gerçek invertör CAPEX bedeli, VUK 10 yıllık doğrusal amortisman defter değeri, "
                "PVsyst VC2 sigorta oranı (%0,43) ve tesisin fiili yıllık enerji geliri üzerinden hesaplanır."
            )

            ref_v_yen = vergi_yuzde if vergi_yuzde > 0 else 25
            ref_v_yen_orani = ref_v_yen / 100.0

            yp1, yp2, yp3 = st.columns(3)
            with yp1:
                deg_yili = st.slider(
                    "İnceleme Yılı (Eski İnvertör Yaşı)",
                    min_value=6, max_value=12, value=8, step=1,
                    help="10. yıldan önce satılırsa amortize edilmemiş defter değerinden sermaye kaybı (vergi avantajı) oluşur; 10. yıl ve sonrasında defter değeri 0 € olur."
                )
            with yp2:
                durus_kaybi_pct = st.slider(
                    "Eski İnvertör Yıllık Duruş / Verim Kaybı (%)",
                    min_value=1.0, max_value=10.0, value=4.5, step=0.5,
                    help="Garanti sonrası arıza/duruş nedeniyle yıllık enerji gelirinde yaşanan tahmini kayıp oranı."
                )
            with yp3:
                hurda_pct = st.slider(
                    "Mevcut İnvertör İkinci El / Hurda Değeri (%)",
                    min_value=0.0, max_value=15.0, value=5.0, step=1.0,
                    help="İnceleme yılında eski invertörlerin piyasa/geri dönüşüm satış değeri (% CAPEX)."
                )

            yillik_gelir_baz = float(res["tablo"].iloc[min(deg_yili, 25)]["Elektrik Satışı"] + res["tablo"].iloc[min(deg_yili, 25)]["Öz Tüketim Tasarrufu"])
            yeni_inv_masraf = inv_p * 0.0193  # %1.5 önleyici bakım + %0.43 VC2 sigorta oranı
            eski_inv_masraf = (inv_p * 0.06) + (yillik_gelir_baz * (durus_kaybi_pct / 100.0)) + (inv_p * 0.0043)

            ya = invertor_yenileme_vergi_analizi(
                inv_p=inv_p,
                degerlendirme_yili=deg_yili,
                eski_yillik_masraf=eski_inv_masraf,
                yeni_yillik_masraf=yeni_inv_masraf,
                piyasa_hurda_orani=hurda_pct / 100.0,
                vergi_orani=ref_v_yen_orani,
                i_vo=iskonto_orani,
                n_kalan=10
            )

            s1, s2, s3, s4 = st.columns(4)
            s1.metric(f"{deg_yili}. Yıl Defter Değeri (DD)", f"{ya['dd_eski']:,.0f} €", f"Kalan VUK: {ya['kalan_vuk_yil']} Yıl")
            s2.metric("Şimdiki Piyasa / Hurda Değeri", f"{ya['piyasa_eski_t0']:,.0f} €")
            if ya["sermaye_farki"] >= 0:
                s3.metric("Sermaye Kaybı (DD − Piyasa)", f"{ya['sermaye_farki']:,.0f} €", f"Vergi Kazancı: +{ya['vergi_etkisi_t0']:,.0f} €")
            else:
                s3.metric("Sermaye Kazancı (Piyasa − DD)", f"{abs(ya['sermaye_farki']):,.0f} €", f"Vergi Yükü: {ya['vergi_etkisi_t0']:,.0f} €")
            s4.metric("Eski İnvertör Vergi Sonrası Değeri", f"{ya['vsd_eski_t0']:,.0f} €", "t = 0 Fırsat Maliyeti")

            karar_vo = "Yenile (Yeni İnvertör)" if (ya["delta_ivo_vo"] is not None and ya["delta_ivo_vo"] >= iskonto_orani) else "Elde Tut (Mevcut İnvertör)"
            karar_vs = "Yenile (Yeni İnvertör)" if (ya["delta_ivo_vs"] is not None and ya["delta_ivo_vs"] >= ya["i_vs"]) else "Elde Tut (Mevcut İnvertör)"

            df_yen_vergi = pd.DataFrame([
                {
                    "Analiz Türü": f"Vergi Öncesi (SM = %{iskonto_yuzde:.2f})",
                    "Mevcut İnvertör EDYM (€/Yıl)": f"{ya['edym_a_vo']:,.0f}",
                    "Yeni İnvertör EDYM (€/Yıl)": f"{ya['edym_b_vo']:,.0f}",
                    "Artımlı İVO (ΔİVO)": f"%{ya['delta_ivo_vo']*100:.2f}" if ya["delta_ivo_vo"] is not None else "< %0",
                    "Ekonomik Karar": karar_vo
                },
                {
                    "Analiz Türü": f"Vergi Sonrası %{ref_v_yen} (SM_VS = %{ya['i_vs']*100:.2f})",
                    "Mevcut İnvertör EDYM (€/Yıl)": f"{ya['edym_a_vs']:,.0f}",
                    "Yeni İnvertör EDYM (€/Yıl)": f"{ya['edym_b_vs']:,.0f}",
                    "Artımlı İVO (ΔİVO_VS)": f"%{ya['delta_ivo_vs']*100:.2f}" if ya["delta_ivo_vs"] is not None else "< %0",
                    "Ekonomik Karar": karar_vs
                }
            ])
            st.markdown(df_yen_vergi.to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

            divo_vo_s = f"%{ya['delta_ivo_vo']*100:.2f}" if ya["delta_ivo_vo"] is not None else "< %0"
            divo_vs_s = f"%{ya['delta_ivo_vs']*100:.2f}" if ya["delta_ivo_vs"] is not None else "< %0"
            if karar_vs.startswith("Yenile"):
                st.success(
                    f"**Yenileme Kararı Değerlendirmesi ({deg_yili}. Yıl):** Mevcut invertörlerin tahmini yıllık bakım ve duruş kaybı maliyeti "
                    f"(**{eski_inv_masraf:,.0f} €/Yıl**), yeni invertörlerin işletme maliyetine (**{yeni_inv_masraf:,.0f} €/Yıl**) kıyasla "
                    f"oldukça yüksektir. Vergi sonrası artımlı verim oranı (**ΔİVO_VS = {divo_vs_s} ≥ %{ya['i_vs']*100:.2f}**) ve yıllık eşdeğer maliyet "
                    f"(**{ya['edym_b_vs']:,.0f} €/Yıl < {ya['edym_a_vs']:,.0f} €/Yıl**) her iki yöntemde de tutarlı biçimde **yenileme** kararını vermektedir."
                )
            else:
                st.warning(
                    f"**Yenileme Kararı Değerlendirmesi ({deg_yili}. Yıl):** Mevcut invertörlerin tahmini yıllık maliyeti ({eski_inv_masraf:,.0f} €/Yıl) "
                    f"altında vergi öncesi ΔİVO (**{divo_vo_s}**) ve vergi sonrası ΔİVO (**{divo_vs_s}**) beklenen minimum kârlılık oranlarının altında "
                    f"kalmakta; ayrıca EDYM karşılaştırması da mevcut ekipmanın daha düşük yıllık maliyetli (**{ya['edym_a_vs']:,.0f} €/Yıl < {ya['edym_b_vs']:,.0f} €/Yıl**) "
                    f"olduğunu doğrulamaktadır. Bu koşullarda mevcut invertörlerin **elde tutulması** daha ekonomiktir."
                )

            st.divider()
            st.markdown("#### PVsyst VC2 Karşılık Modu vs. Gerçekçi Toplu Nakit Çıkışı Karşılaştırması")
            r_pv_mod = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kapasite, bess_birim_cost, "pvsyst", iskonto_orani, vergi_orani, amort_kod)
            r_gr_mod = simulasyon_hesapla(gecerli_kapasite, toplam_panel, bess_kapasite, bess_birim_cost, "gercek", iskonto_orani, vergi_orani, amort_kod)
            df_ymod = pd.DataFrame([
                {
                    "Yenileme Modu": "PVsyst VC2 Baz Modu (12. & 25. Yıl Karşılık)",
                    "NŞD (€)": f"{r_pv_mod['nbd']:,.0f}",
                    "İVO (%)": f"%{r_pv_mod['ivo']*100:.2f}" if r_pv_mod["ivo"] else "< %0",
                    "İskontolu GÖS": f"{r_pv_mod['gos_isk']:.1f} Yıl" if r_pv_mod["gos_isk"] else "> 25 Yıl",
                    "12. Yıl OPEX (€)": f"{r_pv_mod['tablo'].iloc[12]['İşletme Gideri']:,.0f}"
                },
                {
                    "Yenileme Modu": f"Gerçekçi Toplu Yenileme (12. Yıl {inv_p:,.0f} € + Enflasyon)",
                    "NŞD (€)": f"{r_gr_mod['nbd']:,.0f}",
                    "İVO (%)": f"%{r_gr_mod['ivo']*100:.2f}" if r_gr_mod["ivo"] else "< %0",
                    "İskontolu GÖS": f"{r_gr_mod['gos_isk']:.1f} Yıl" if r_gr_mod["gos_isk"] else "> 25 Yıl",
                    "12. Yıl OPEX (€)": f"{r_gr_mod['tablo'].iloc[12]['İşletme Gideri']:,.0f}"
                }
            ])
            st.markdown(df_ymod.to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

# ==============================================================================
# 3. PVSYST: SİSTEM ÖZETİ SAYFASI (VC2 VERİLERİYLE GÜNCELLENDİ)
# ==============================================================================
elif gorunum == "PVsyst: Sistem Özeti":
    st.title("PVsyst Raporu: Sistem ve Meteoroloji Özeti (V8.1.8 — VC2)")

    if res is None:
        st.warning("Lütfen sol menüden en az 1 uygun bina seçin.")
    else:
        st.success(f"Aktif Senaryo: {len(gecerli_bina_isimleri)} Bina | Toplam {gecerli_kapasite:,.2f} kWp Kurulu Güç")

        st.markdown("### 1. Coğrafi Konum, Proje Ayarları ve Ufuk Tanımlaması")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Enlem", "39.9198 °K")
        c2.metric("Boylam", "41.2401 °D")
        c3.metric("Rakım", "1810 m")
        c4.metric("Saat Dilimi", "UTC+3")
        st.info("**Hava Durumu Verileri:** Meteonorm 9.0 dll, Sat=%100 - Sentetik (Erzurum Dadaşköy)")
        st.markdown("**Ufuk Verisi:** PVGIS web sitesi API'sinden alınmıştır. Ortalama yükseklik 2.5°, Albedo faktörü 0.79, Difüz faktör 0.99.")

        st.markdown("### 2. Kolektör Alanının Özellikleri ve Sistem Özeti")
        s1, s2, s3, s4, s5 = st.columns(5)
        s1.metric("Toplam Nominal Güç", f"{gecerli_kapasite:,.2f} kWp")
        s2.metric("Panel Sayısı", f"{toplam_panel:,} Adet")
        s3.metric("İnvertör Sayısı", f"{inv_sayisi} Adet")
        s4.metric("Performans Oranı (PR)", "%84.68")
        s5.metric("Üretilebilir Enerji", "1.616 kWh/kWp/yıl")

        st.markdown("### 3. Bilanço ve Genel Sonuçlar (Aylık — PVsyst VC2)")
        esolar_oran = res["esolar_y1"] / ESOLAR_FULL if ESOLAR_FULL > 0 else 0.0
        egrid_oran = res["egrid_y1"] / EGRID_FULL if EGRID_FULL > 0 else 0.0

        ay_esolar = [82.945, 85.642, 108.783, 107.012, 125.018, 122.076, 127.576, 130.766, 107.664, 106.718, 90.132, 66.292, 1260.624]
        ay_egrid = [69.662, 111.692, 206.846, 228.701, 264.300, 315.245, 320.956, 288.086, 247.368, 159.459, 83.568, 61.479, 2357.363]

        bilanco_data = {
            "Ay": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara", "Yıl"],
            "GlobHor (kWh/m²)": [70.3, 91.8, 147.7, 164.5, 198.8, 229.5, 236.7, 213.9, 170.4, 120.4, 75.9, 58.4, 1778.2],
            "T_Amb (°C)": [-10.44, -8.04, -0.45, 5.65, 10.55, 15.05, 19.25, 19.75, 14.65, 8.25, 0.25, -7.24, 5.68],
            "GlobInc (kWh/m²)": [84.9, 107.3, 163.7, 173.1, 202.5, 230.5, 239.6, 222.4, 185.4, 136.8, 90.9, 71.9, 1908.8],
            "E_Solar (Öz Tük. - MWh)": [round(x * esolar_oran, 1) for x in ay_esolar],
            "E_Grid (Şebeke - MWh)": [round(x * egrid_oran, 1) for x in ay_egrid],
        }
        st.markdown(pd.DataFrame(bilanco_data).to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

        st.markdown("### 4. Optik Faktörler (Transpozisyon, IAM, Gölgelemeler)")
        optik_data = {
            "Ay": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara", "Yıl"],
            "FTransp (oran)": [1.208, 1.169, 1.108, 1.052, 1.018, 1.004, 1.012, 1.040, 1.088, 1.137, 1.198, 1.232, 1.073],
            "FIAMShd (oran)": [0.818, 0.840, 0.913, 0.951, 0.965, 0.967, 0.968, 0.968, 0.963, 0.939, 0.892, 0.818, 0.935]
        }
        st.markdown(pd.DataFrame(optik_data).to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

        st.markdown("### 5. Sistem Kayıpları, Diyagramlar ve Tek Hat Şeması")
        col_img1, col_img2 = st.columns(2)
        with col_img1:
            if os.path.exists("kayiplar.png"):
                st.image("kayiplar.png", caption="Kayıplar Diyagramı", use_container_width=True)
            if os.path.exists("cikis.png"):
                st.image("cikis.png", caption="Günlük Çıkış Dağılımı", use_container_width=True)
        with col_img2:
            if os.path.exists("izo.png"):
                st.image("izo.png", caption="İzo Gölgeleme Diyagramı", use_container_width=True)
            if os.path.exists("tekhat.png"):
                st.image("tekhat.png", caption="Tek Hat Şeması", use_container_width=True)

        st.info(
            "**Teknik Performans Değerlendirmesi:** Erzurum'un 1.810 m rakımı ve düşük yıllık ortalama ortam sıcaklığı (5,68 °C), "
            "PV modüllerindeki ısıl kayıpları sınırlandırarak %84,68 gibi yüksek bir Performans Oranı (PR) ve 1.616 kWh/kWp/yıl "
            "özgül üretim verimi elde edilmesini sağlamaktadır."
        )

# ==============================================================================
# 4. PVSYST: FİNANSAL RAPOR SAYFASI (VC2 VERİLERİYLE GÜNCELLENDİ)
# ==============================================================================
elif gorunum == "PVsyst: Finansal Rapor":
    st.title("PVsyst Raporu: Finansal Analiz (V8.1.8 — VC2)")

    if res is None:
        st.warning("Lütfen sol menüden en az 1 uygun bina seçin.")
    else:
        st.markdown("### Kurulum Maliyetleri (CAPEX) — %100 Amortismana Tabi (10 Yıl VUK)")
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            st.markdown(f"- **PV Modül (120 €/ad):** {res['capex_modul']:,.2f} EUR ({toplam_panel:,} Adet)")
            st.markdown(f"- **Panel Sehpaları (41,50 €/ad):** {res['capex_sehpa']:,.2f} EUR")
            st.markdown(f"- **İnvertör (5.500 €/ad):** {res['capex_inv_ekipman']:,.2f} EUR ({inv_sayisi} Adet)")
            st.markdown(f"- **Diğer Parçalar & BOS (Donatı/Kablo/SCADA):** {res['capex_bos_deg'] + res['capex_izleme_olcum']:,.2f} EUR")
        with col_c2:
            st.markdown(f"- **Kurulum, Sevkiyat & Ayarlar:** {res['capex_modul_kurulum'] + res['capex_inv_kurulum'] + res['capex_sevkiyat_ayar']:,.2f} EUR")
            st.markdown(f"- **Şebeke Bağlantısı (Trafo/Köşk):** {res['capex_sebeke']:,.2f} EUR")
            st.markdown(f"- **Arazi Hazırlığı, Etüt ve Sigorta:** {res['capex_arazi_haz'] + res['capex_etut'] + res['capex_sigorta_kur']:,.2f} EUR")
            if bess_kapasite > 0:
                st.markdown(f"- **Batarya Depolama (BESS — {bess_kapasite:,} kWh):** {res['capex_bess']:,.2f} EUR")
            st.success(f"**TOPLAM CAPEX:** {res['capex_toplam']:,.2f} EUR (Özgül Yatırım: {res['ozgul_capex']:.2f} EUR/Wp)")

        st.markdown("### İşletme Maliyetleri (OPEX) ve Tarife Parametreleri")
        col_o1, col_o2 = st.columns(2)
        with col_o1:
            st.markdown(f"- **1. Yıl Baz OPEX (Bakım/SCADA/Temizlik/Sigorta/İdari):** {res['opex_y1']:,.2f} EUR/Yıl")
            st.markdown(f"- **25 Yıl Enflasyonlu Ortalama OPEX:** {res['ort_opex_enf']:,.2f} EUR/Yıl")
            st.markdown(f"- **İnvertör Yenileme Modu:** {inv_mod_secim}")
        with col_o2:
            st.markdown("- **Şebekeye Satış Tarifesi (1–10. Yıl YEKDEM):** 0.04720 EUR/kWh (+%2/yıl)")
            st.markdown("- **11–25. Yıl PTF Düşüşü:** -%37.0 (yaklaşık 0.0297 EUR/kWh)")
            st.markdown("- **Öz Tüketim Tasarrufu Tarifesi:** 0.12000 EUR/kWh (+%2/yıl)")
            st.markdown(f"- **İskonto:** %{iskonto_yuzde:.2f} | **Vergi:** %{vergi_yuzde} | **Amortisman:** 10 Yıl ({amort_secim})")

        st.divider()

        st.markdown("### 📈 Detaylı Ekonomik Sonuçlar (EUR) — 25 Yıllık Nakit Akışı")
        df_fin = res["tablo"][[
            "Yıl", "Elektrik Satışı", "Öz Kaynak", "İşletme Gideri",
            "Amortisman Payı", "Vergiye Tabi Gelir", "Vergiler",
            "Net Kâr", "Öz Tüketim Tasarrufu", "Birikmiş İskontolu Kâr", "% İtfa"
        ]].copy()
        df_fin_html = df_fin.copy()
        for col in df_fin_html.columns:
            if col == "Yıl":
                df_fin_html[col] = df_fin_html[col].astype(int).astype(str)
            elif col == "% İtfa":
                df_fin_html[col] = df_fin_html[col].apply(lambda x: f"% {x:.1f}")
            else:
                df_fin_html[col] = df_fin_html[col].apply(lambda x: f"{x:,.0f}")
        st.markdown(df_fin_html.to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)

# ==============================================================================
# 5. PVSYST: KARBON BİLANÇOSU SAYFASI (VC2 VERİLERİYLE GÜNCELLENDİ)
# ==============================================================================
elif gorunum == "PVsyst: Karbon Bilançosu":
    st.title("PVsyst Raporu: CO₂ Emisyon Bilançosu (V8.1.8 — VC2)")

    if res is None:
        st.warning("Lütfen sol menüden en az 1 uygun bina seçin.")
    else:
        brut_onlenen = 44229.9 * oran
        modul_lce = gecerli_kapasite * 1.713
        sehpa_kg = 120000.0 * oran
        sehpa_lce = (sehpa_kg * 3.26) / 1000.0
        inv_lce = (inv_sayisi * 323.0) / 1000.0
        bess_lce = bess_kapasite * 0.085
        toplam_lce = modul_lce + sehpa_lce + inv_lce + bess_lce
        net_onlenen = (37940.922 * oran) - bess_lce
        yillik_onlenen = (res["uretim_y1"] * 0.489) / 1000.0
        cpbt = toplam_lce / yillik_onlenen if yillik_onlenen > 0 else 0.0

        st.markdown("Sistem Ömrü (25 Yıl) Boyunca Karbon Geri Ödeme ve Net Azaltım (IEA Türkiye: `489 gCO₂/kWh`)")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Brüt Önlenen Emisyon", f"{brut_onlenen:,.1f} tCO₂")
        c2.metric("Sistem Gömülü Karbonu (LCE)", f"{toplam_lce:,.2f} tCO₂")
        c3.metric("Net Önlenen CO₂ (25 Yıl)", f"{net_onlenen:,.1f} tCO₂")
        c4.metric("Karbon Geri Ödeme Süresi", f"{cpbt:.2f} Yıl")

        yillar_co2 = list(range(0, 26))
        co2_bilanco = [-toplam_lce]
        birikimli_co2 = -toplam_lce
        for y in range(1, 26):
            birikimli_co2 += yillik_onlenen * ((1.0 - 0.004) ** (y - 1))
            co2_bilanco.append(birikimli_co2)

        fig_co2 = go.Figure()
        fig_co2.add_trace(go.Scatter(x=yillar_co2, y=co2_bilanco, mode="lines+markers", name="Net CO₂ Bilançosu", line=dict(color="forestgreen", width=3)))
        fig_co2.add_hline(y=0, line_dash="dash", line_color="red", annotation_text="Karbon Nötr Noktası")
        fig_co2.update_layout(
            title="Zaman İçinde Kümülatif CO₂ Tasarrufu (tCO₂)",
            xaxis_title="Yıl", yaxis_title="Bilanço (tCO₂)", height=340, margin=dict(t=40, b=10, l=10, r=10)
        )
        st.plotly_chart(fig_co2, use_container_width=True)

        st.success(
            f"**Çevresel Sürdürülebilirlik Değerlendirmesi:** Tesisin üretim ve kurulum aşamalarından kaynaklanan toplam gömülü karbonu "
            f"(**{toplam_lce:,.1f} tCO₂**), işletmeye alındıktan yalnızca **{cpbt:.2f} yıl** içinde temiz elektrik üretimiyle dengelenmektedir. "
            f"25 yıllık ömür boyunca sağlanan **{net_onlenen:,.0f} tCO₂** net emisyon azaltımı, kampüsün karbon ayak izini kalıcı biçimde düşürmektedir."
        )

        st.divider()
        st.markdown("### Sistem Yaşamında Emisyon Ayrıntıları (Gömülü Karbon — LCE)")
        lce_satirlar = [
            {"Öğe": "PV Modülleri (Çin)", "Birim LCE Katsayısı": "1.713 kgCO₂/kWp", "Miktar": f"{gecerli_kapasite:,.2f} kWp", "Alt Toplam (tCO₂)": f"{modul_lce:,.2f}"},
            {"Öğe": "Taşıyıcı Sehpalar (Türkiye)", "Birim LCE Katsayısı": "3.26 kgCO₂/kg", "Miktar": f"{sehpa_kg:,.0f} kg", "Alt Toplam (tCO₂)": f"{sehpa_lce:,.2f}"},
            {"Öğe": "İnvertörler (Türkiye)", "Birim LCE Katsayısı": "323 kgCO₂/birim", "Miktar": f"{inv_sayisi} Adet", "Alt Toplam (tCO₂)": f"{inv_lce:,.2f}"},
        ]
        if bess_kapasite > 0:
            lce_satirlar.append(
                {"Öğe": "BESS Batarya Sistemi (LFP)", "Birim LCE Katsayısı": "85 kgCO₂/kWh", "Miktar": f"{bess_kapasite:,} kWh", "Alt Toplam (tCO₂)": f"{bess_lce:,.2f}"}
            )

        st.markdown(pd.DataFrame(lce_satirlar).to_html(index=False, classes="table table-striped table-dark"), unsafe_allow_html=True)