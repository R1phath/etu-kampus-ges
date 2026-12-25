"""Birim testleri: streamlit arayüzü olmadan çekirdek fonksiyonlar (AppTest'ten bağımsız)."""
import sys, os, glob, types, math, numpy as np
sys.argv = ["x"]
BURASI = os.path.dirname(os.path.abspath(__file__))
# Modülü arayüz kodu çalışmadan içe aktarmak için yalnızca 'ARAYÜZ' başlığına kadar olan kısmı yürüt
src = open(os.path.join(BURASI, "kampus_ges_kds.py"), encoding="utf-8").read()
kes = src.index("# ARAYÜZ\n")
ns = {}
exec(compile(src[:kes], "kds_cekirdek", "exec"), ns)
g = types.SimpleNamespace(**ns)
hata = 0
def kontrol(ad, kosul, bilgi=""):
    global hata
    print(("OK  " if kosul else "FAIL"), ad, bilgi)
    hata += (not kosul)

taban = dict(kwp=g.CAP_FULL, panels=g.PANEL_FULL, bess_kwh=0.0, iskonto=0.075, vergi_orani=0.0, is_modeli="kamu")
r = g.simulasyon_hesapla(inv_yenileme_modu="pvsyst", **taban)
tb = r["tablo"]; maks = 0.0
for yil, (ps, po, pt, pb) in g.PVSYST_VC2_YILLIK.items():
    row = tb.iloc[yil]
    maks = max(maks, abs(row["Elektrik Satışı"] - ps), abs(row["İşletme Gideri"] - po),
               abs(row["Öz Tüketim Tasarrufu"] - pt), abs(row["Birikmiş İskontolu Kâr"] - pb))
kontrol("PVsyst mutabakat: 25 yıl × 4 kalem maks. fark ≤ 0,84 €", maks <= 0.84 + 1e-9, f"({maks:.4f} €)")
kontrol("Mutabakat NBD", abs(r["nbd"] - g.PVSYST_VC2_OZET["NBD (€)"]) < 1.0, f"({r['nbd']:,.2f})")

kontrol("Mutabakat modu VC2 düşüşünü (%37) kullanır", r["sure_sonu_dusus"] == g.PVSYST_VC2_SURE_SONU_DUSUS == 0.37)
r_acik = g.simulasyon_hesapla(inv_yenileme_modu="pvsyst", sure_sonu_dusus=0.45, **taban)
kontrol("Açık düşüş değeri mutabakat modunda da uygulanır (Tornado/MC)", r_acik["sure_sonu_dusus"] == 0.45 and r_acik["nbd"] < r["nbd"])

# --- PAKET 4: ETKB-EVÇED 2024 emisyon faktörleri ---
kontrol("Eski tek faktör SEBEKE_EMISYON kaldırıldı", "SEBEKE_EMISYON" not in src and not hasattr(g, "SEBEKE_EMISYON"))
kontrol("EMISYON_KAPSAM2 = 0,462 (FRM-042)", g.EMISYON_KAPSAM2 == 0.462)
kontrol("EMISYON_BIRLESIK_MARJ = 0,6422 (FRM-039)", g.EMISYON_BIRLESIK_MARJ == 0.6422)
kontrol("CM = 0,75·OM + 0,25·BM ≈ 0,6422", abs(0.75 * 0.7499 + 0.25 * 0.3192 - g.EMISYON_BIRLESIK_MARJ) < 5e-5)
kb = g.karbon_bilancosu(r, 0)
kontrol("Öz tüketim + veriş kaçınılanı = brüt", abs(kb["oz_onlenen"] + kb["veris_onlenen"] - kb["brut_onlenen"]) < 1e-6)
uret = sum(r["yillik"]["uretim"]) * g.EMISYON_BIRLESIK_MARJ / 1000
kontrol("BESS yokken brüt = üretim × 0,6422", abs(kb["brut_onlenen"] - uret) < 1e-6, f"({kb['brut_onlenen']:,.1f} t)")
kontrol("Kapsam 2 = öz tüketim × 0,462", abs(kb["kapsam2_azaltim"] - sum(r["yillik"]["esolar"]) * 0.462 / 1000) < 1e-6,
        f"({kb['kapsam2_azaltim']:,.1f} t; 1. yıl {kb['yillik_kapsam2'][0]:,.2f})")
kontrol("Öz tüketim enerji payı = E_Solar/GEN", abs(kb["oz_enerji_pay"] - g.ESOLAR_FULL / g.GEN_FULL) < 1e-9, f"({kb['oz_enerji_pay']:.4f})")
kontrol("CPBT = LCE / 1. yıl kaçınılan", abs(kb["cpbt"] - kb["toplam_lce"] / (g.GEN_FULL * 0.6422 / 1000)) < 1e-9, f"({kb['cpbt']:.3f} yıl)")
kb_alt = g.karbon_bilancosu(r, 0, ef_oz=0.462, ef_veris=0.462)
kb_ayr = g.karbon_bilancosu(r, 0, ef_oz=0.462, ef_veris=0.6422)
kontrol("Alt sınır < ayrışık < baz", kb_alt["brut_onlenen"] < kb_ayr["brut_onlenen"] < kb["brut_onlenen"])
kontrol("Kapsam 2 senaryodan bağımsız", kb_alt["kapsam2_azaltim"] == kb_ayr["kapsam2_azaltim"] == kb["kapsam2_azaltim"])
kontrol("Öğrenci başına 25 yıl net", abs(kb["ogr_t_25_net"] - kb["net_onlenen"] / g.OGRENCI_SAYISI) < 1e-12)
rb = g.simulasyon_hesapla(inv_yenileme_modu="gercek", **{**taban, "bess_kwh": 1000.0})
kbb = g.karbon_bilancosu(rb, 1000.0)
kayip = sum(rb["yillik"]["uretim"]) - sum(a + b for a, b in zip(rb["yillik"]["esolar"], rb["yillik"]["egrid"]))
kontrol("BESS ile kaçınılan emisyon batarya kaybı kadar düşer", kayip > 0 and abs(sum(rb["yillik"]["uretim"]) * 0.6422 / 1000 - kbb["brut_onlenen"] - kayip * 0.6422 / 1000) < 1e-6,
        f"(kayıp {kayip:,.0f} kWh)")

s1 = g.sosyal_nbd(r, kb, 50, yekg_fiyati=g.YEKG_FIYATI, mod="karbon")
s0 = g.sosyal_nbd(r, kb, 50, yekg_fiyati=g.YEKG_FIYATI, mod="yekg")
kontrol("YEK-G varsayılanı 0,05 €/MWh", g.YEKG_FIYATI == 0.05)
kontrol("YEK-G kaydırıcısı 0,00–0,50, adım 0,01", 'st.slider("YEK-G / yeşil sertifika değeri (€/MWh)", 0.00, 0.50, YEKG_FIYATI, 0.01, format="%.2f"' in src)
kontrol("δ=1: YEK-G toplama girmez", abs(s1["sosyal"] - (r["nbd"] + s1["karbon_bd"] - s1["lce_maliyeti"])) < 1e-6)
kontrol("δ=0: karbon toplama girmez", abs(s0["sosyal"] - (r["nbd"] + s0["yekg_bd"])) < 1e-6)
kontrol("Karbon fiyatı 0 → sosyal = finansal (δ=1)", abs(g.sosyal_nbd(r, kb, 0, mod="karbon")["sosyal"] - r["nbd"]) < 1e-9)
try:
    g.sosyal_nbd(r, kb, 50, mod="ikisi"); kontrol("Geçersiz mod hata verir", False)
except ValueError:
    kontrol("Geçersiz mod hata verir", True)

mc = g.monte_carlo({**taban, "inv_yenileme_modu": "gercek"}, n=600, seed=1)
oz = g.mc_ozet(mc)
kontrol("mc_ozet P5..P95 anahtarları", all(f"nbd_p{q}" in oz and f"iko_p{q}" in oz and f"gos_p{q}" in oz for q in (5, 10, 50, 90, 95)))
kontrol("Yüzdelikler monoton", oz["nbd_p5"] <= oz["nbd_p10"] <= oz["nbd_p50"] <= oz["nbd_p90"] <= oz["nbd_p95"])

X = np.array([[-120.0, 3, 4, 5], [40.0, 2, 3, 3], [300.0, 5, 5, 4]])
Xp = g.pozitif_otele(X)
kontrol("pozitif_otele: tüm değerler > 0", (Xp > 0).all())
kontrol("pozitif_otele: sıra korunur", list(np.argsort(Xp[:, 0])) == list(np.argsort(X[:, 0])))
kontrol("pozitif_otele: pozitif sütunlar değişmez", np.allclose(Xp[:, 1:], X[:, 1:]))
C = g.topsis(X, [0.4554, 0.2628, 0.1409, 0.1409])
kontrol("TOPSIS negatif girdiyle C ∈ [0,1]", ((C >= 0) & (C <= 1)).all() and np.isfinite(C).all(), str(np.round(C, 4)))
kontrol("YİD etiketi kalmadı", "YİD" not in src)
w, cr, lam = g.ahp_agirliklari(g.AHP_KARSILASTIRMA)
kontrol("AHP CR < 0,10", cr < 0.10, f"(w={np.round(w, 4)}, CR={cr:.4f})")

# --- Özgül verim belirsizliği: PVGIS-SARAH3 (2005–2023) + PVsyst VC2 P50–P90 sistem belirsizlikleri ---
kontrol("PVGIS_IKLIM_SIGMA = 0,031648", g.PVGIS_IKLIM_SIGMA == 0.031648)
kontrol("PVSYST_SISTEM_SIGMA = √(1² + 0,5² + 1² + 1²) %", abs(g.PVSYST_SISTEM_SIGMA - 0.0180278) < 1e-6,
        f"({g.PVSYST_SISTEM_SIGMA:.6f})")
rss = math.sqrt(g.PVGIS_IKLIM_SIGMA ** 2 + g.PVSYST_SISTEM_SIGMA ** 2)
kontrol("RSS birleşik σ ≈ %3,642", abs(rss - 0.036423) < 1e-6, f"({rss:.6f})")
kontrol("SIGMA_VERIM_BAZ == 0,0364", g.SIGMA_VERIM_BAZ == 0.0364, f"({g.SIGMA_VERIM_BAZ})")
kontrol("MC_VARSAYILAN['sigma_verim'] == 0,0364", g.MC_VARSAYILAN["sigma_verim"] == 0.0364)
kontrol("monte_carlo varsayılan dağılımı σ_verim = 0,0364", mc["dagilim"]["sigma_verim"] == 0.0364)
vb = [b for b in g.TORNADO_BANTLARI if b[0] == "verim_carpan"]
kontrol("Tornado'da tek verim_carpan bandı", len(vb) == 1)
_, v_etiket, v_alt, v_ust, v_bicim = vb[0]
kontrol("Tornado verim bandı = 1 ∓ 1,2816 × 0,0364",
        abs(v_alt - (1 - 1.2816 * 0.0364)) < 1e-12 and abs(v_ust - (1 + 1.2816 * 0.0364)) < 1e-12,
        f"({v_alt:.6f} / {v_ust:.6f} → {v_bicim(v_alt)} / {v_bicim(v_ust)})")
kontrol("Tornado verim etiketi", v_etiket == "Özgül verim (P90 / P10, σ = %3,64)", f"({v_etiket})")
blok = src[src.index("TORNADO_BANTLARI = ["):src.index("def tornado_analizi")]
kontrol("Eski σ = %4,5 kalıntısı yok", "0.045" not in blok and '"sigma_verim": 0.045' not in src)
kontrol("Slider varsayılanı 3,64, adım 0,01", 'round(SIGMA_VERIM_BAZ * 100, 2), 0.01, format="%.2f"' in src)
kontrol("İnvertör arıza/duruş kaydırıcıları korunmuş (4.5, 0.5)",
        src.count('"9. yıl arıza ve kesinti maliyeti (ekipman bedelinin %\'si)", 1.0, 10.0, 4.5, 0.5)') == 1
        and src.count('"Mevcut invertör yıllık duruş / verim kaybı (gelirin %\'si)", 1.0, 10.0, 4.5, 0.5)') == 1)
kontrol("PVGIS/Meteonorm verim oranı ≈ 0,8903", abs(g.PVGIS_VERIM_ORANI - 1699.38 / 1908.8) < 1e-15
        and abs(g.PVGIS_VERIM_ORANI - 0.8903) < 5e-5, f"({g.PVGIS_VERIM_ORANI:.6f})")
rg = g.simulasyon_hesapla(inv_yenileme_modu="gercek", **taban)
rs = g.simulasyon_hesapla(inv_yenileme_modu="gercek", verim_carpan=g.PVGIS_VERIM_ORANI, **taban)
kontrol("PVGIS stres testinde NBD > 0 ve İKO > SM", rs["nbd"] > 0 and rs["ivo"] > 0.075,
        f"(NBD {rs['nbd']:,.0f} €, İKO %{rs['ivo'] * 100:.2f}, İGÖS {rs['gos_isk']:.2f} yıl, LCOE {rs['lcoe']:.4f})")
kontrol("KDV dâhil Kamu ana senaryosu (gerçekçi, %45) NBD = 921.389,58 €", abs(rg["nbd"] - 921_389.58) < 0.5, f"({rg['nbd']:,.2f})")
rg0 = g.simulasyon_hesapla(inv_yenileme_modu="gercek", kdv_orani=0.0, **taban)
kontrol("KDV'siz eski baz NBD = 1.275.282 € yeniden üretilir", abs(rg0["nbd"] - 1_275_282.41) < 0.5, f"({rg0['nbd']:,.2f})")
kontrol("Gerçekçi mod ampirik düşüşü (%45) kullanır", rg["sure_sonu_dusus"] == g.SURE_SONU_DUSUS == 0.45)
r37 = g.simulasyon_hesapla(inv_yenileme_modu="gercek", sure_sonu_dusus=0.37, kdv_orani=0.0, **taban)
kontrol("Düşüş %37 ile eski baz NBD (1.318.075 €) yeniden üretilir", abs(r37["nbd"] - 1_318_075.06) < 0.5, f"({r37['nbd']:,.2f})")

# --- PAKET 1: tarife belirsizliği ---
mv = g.MC_VARSAYILAN
kontrol("σ_alış = 0,17, σ_satış = 0,22, tek σ_tarife yok", mv["sigma_alis"] == 0.17 and mv["sigma_satis"] == 0.22 and "sigma_tarife" not in mv)
kontrol("ρ = 0,90", mv["rho"] == 0.90)
kontrol("σ_artış = 0,015, artış ortalaması = ENFLASYON = 0,02 (KORU)", mv["sigma_artis"] == 0.015 and mv["artis_ort"] == g.ENFLASYON == 0.02)
kontrol("Düşüş Üçgen [0,25; 0,45; 0,70]", mv["dusus_min"] == 0.25 and g.SURE_SONU_DUSUS == 0.45 and mv["dusus_max"] == 0.70)
mc_a = g.monte_carlo({**taban, "inv_yenileme_modu": "gercek"}, n=400, seed=7, sigma_tarife=0.15)
mc_b = g.monte_carlo({**taban, "inv_yenileme_modu": "gercek"}, n=400, seed=7, sigma_alis=0.15, sigma_satis=0.15)
kontrol("Geriye uyumluluk: sigma_tarife ikisine de atanır", np.allclose(mc_a["nbd"], mc_b["nbd"])
        and mc_a["dagilim"]["sigma_alis"] == mc_a["dagilim"]["sigma_satis"] == 0.15)
kontrol("Kırpılmış normal korunur (lognormal yok)", "np.clip(1.0 + d[\"sigma_alis\"] * Z[:, 0], 0.30, 2.50)" in src and "rng.lognormal" not in src)
kontrol("Alt kırpma oranı < %0,1 (baz)", mc["kirpma_orani"] < 0.001, f"(%{mc['kirpma_orani'] * 100:.3f})")
kontrol("Örneklem ρ ≈ 0,90", abs(mc["gercek_rho"] - 0.90) < 0.05, f"({mc['gercek_rho']:.3f})")
tb_ = {b[0]: b for b in g.TORNADO_BANTLARI}
kontrol("Tornado 8 satır", len(g.TORNADO_BANTLARI) == 8)
kontrol("Tornado öz tüketim ±%20 (KORU)", abs(tb_["oztuk_tarifesi"][2] - 0.096) < 1e-12 and abs(tb_["oztuk_tarifesi"][3] - 0.144) < 1e-12)
kontrol("Tornado satış ±%25", abs(tb_["satis_tarifesi"][2] - 0.0472 * 0.75) < 1e-12 and abs(tb_["satis_tarifesi"][3] - 0.0472 * 1.25) < 1e-12)
kontrol("Tornado düşüş %70 / %25", tb_["sure_sonu_dusus"][2:4] == (0.70, 0.25))
kontrol("Tornado artış %0 / %4 ve iskonto %9 / %6 (KORU)", tb_["oztuk_artis"][2:4] == (0.00, 0.04) and tb_["iskonto"][2:4] == (0.090, 0.060))
kontrol("İki σ kaydırıcısı (17,0 / 22,0) ve ρ 0,90 varsayılanı",
        '"Öz tüketim seviye σ (%)", 0.0, 40.0, MC_VARSAYILAN["sigma_alis"] * 100' in src
        and '"Satış bedeli seviye σ (%)", 0.0, 40.0, MC_VARSAYILAN["sigma_satis"] * 100' in src
        and 'MC_VARSAYILAN["rho"], 0.05' in src)
kontrol("Gösterim kuru 55,13 TL/€", g.EUR_TL_GOSTERIM == 55.13 and "value=EUR_TL_GOSTERIM" in src and "55.8" not in src)
kontrol("İskonto %7,50 ve EUR enflasyonu %2,0 (KORU)", g.ISKONTO_BAZ == 0.075 and g.ENFLASYON == 0.02)

# --- PAKET 3: BESS kullanılabilir kWh ---
kontrol("BESS sabitleri (300 €/kWh kull., DoD 1,00, RTE 0,88, 300 çevrim, O&M %2, 15. yıl %50)",
        (g.BESS_BIRIM_FIYAT, g.BESS_DOD, g.BESS_RTE, g.BESS_YILLIK_CEVRIM, g.BESS_OPEX_ORANI, g.BESS_YENILEME_YILI,
         g.BESS_YENILEME_ORANI) == (300.0, 1.00, 0.88, 300.0, 0.02, 15, 0.50))
kontrol("BESS kaydırıcısı 100–800, varsayılan 300",
        '"BESS Birim Maliyeti (€/kWh kullanılabilir)", min_value=100, max_value=800, value=int(BESS_BIRIM_FIYAT)' in src)
kontrol("Kamu: BESS yatırımı 300 €/kWh × 1,20 KDV", abs(rb["capex_bess"] - 360_000.0) < 1e-6)
kontrol("BESS O&M = CAPEX × %2", abs(rb["opex_bess"] - 7200.0) < 1e-9)
re15 = rb["yillik"]["reinv"]
inv_re = (rb["capex_inv_ekipman"] + rb["capex_inv_kurulum"]) * 1.02 ** 11
kontrol("BESS yenilemesi 15. yılda %50, 12. yılda yalnızca invertör",
        abs(re15[14] - 360_000 * 0.5 * 1.02 ** 14) < 1e-6 and abs(re15[11] - inv_re) < 1e-6 and sum(1 for x in re15 if x > 0) == 2)
kaydirilan = rb["esolar_y1"] - r["esolar_y1"]
kontrol("Kaydırılan enerji ≤ kapasite × 300 çevrim × RTE (DoD 1,00)", 0 < kaydirilan <= 1000 * 300 * 0.88 + 1e-6, f"({kaydirilan:,.0f} kWh)")
rt = g.simulasyon_hesapla(kwp=g.CAP_FULL, panels=g.PANEL_FULL, bess_kwh=1000.0, is_modeli="ticari", vergi_orani=0.25)
kontrol("Vergili model: her yeniden yatırım 10 yıl amorti (Σ amortisman = CAPEX + Σ yenileme)",
        abs(rt["tablo"]["Amortisman Payı"].sum() - rt["capex_toplam"] - rt["toplam_yenileme"]) < 1e-6)
d_ = lambda p: g.simulasyon_hesapla(inv_yenileme_modu="gercek", bess_birim_fiyat=p, **{**taban, "bess_kwh": 1000.0})["nbd"] - rg["nbd"]
kontrol("BESS başabaş (KDV dâhil Kamu) ≈ 148,2 €/kWh KDV hariç", d_(147.5) > 0 > d_(149.0) and d_(300.0) < 0, f"(ΔNBD@300 = {d_(300.0):,.0f} €)")
d0_ = lambda p: g.simulasyon_hesapla(inv_yenileme_modu="gercek", bess_birim_fiyat=p, kdv_orani=0.0, **{**taban, "bess_kwh": 1000.0})["nbd"] - rg0["nbd"]
kontrol("BESS başabaş (KDV'siz) ≈ 177,9 €/kWh kull.", d0_(177.0) > 0 > d0_(178.5))
d250 = lambda p: g.simulasyon_hesapla(inv_yenileme_modu="gercek", bess_birim_fiyat=p, bess_cevrim=250, **{**taban, "bess_kwh": 1000.0})["nbd"] - rg["nbd"]
kontrol("250 çevrimde başabaş düşer (≈ 123,5 €/kWh)", d250(123.0) > 0 > d250(124.0))

# --- İnvertör sigorta sabiti ---
kontrol("Açıklamasız 0.0043 kalmadı; INV_SIGORTA_ORANI = 0,0043", g.INV_SIGORTA_ORANI == 0.0043
        and src.count("0.0043") == 1 and "inv_p_vs * INV_SIGORTA_ORANI" in src)

# Ekli PVGIS-SARAH3 CSV dosyası aynı klasördeyse σ_iklim ve ortalama ışınım ondan yeniden hesaplanır
csv = sorted(glob.glob(os.path.join(BURASI, "*Monthlydata_39.920_41.240_SA3_2005_2023*.csv")))
if csv:
    satir = [l.split() for l in open(csv[0], encoding="utf-8") if l.split() and l.split()[0].isdigit() and len(l.split()) == 5]
    yillik = {}
    for y, ay, hh, hi, t in satir:
        yillik[int(y)] = yillik.get(int(y), 0.0) + float(hi)
    hi_y = np.array(list(yillik.values()))
    kontrol("CSV: 19 yıl × 12 ay = 228 gözlem", len(satir) == 228 and len(yillik) == 19)
    kontrol("CSV: ortalama H(i) = 1.699,38 kWh/m²", round(hi_y.mean(), 2) == g.PVGIS_GLOBINC_ORT, f"({hi_y.mean():.4f})")
    kontrol("CSV: σ_iklim (ddof=1) = %3,1648", round(hi_y.std(ddof=1) / hi_y.mean(), 6) == g.PVGIS_IKLIM_SIGMA,
            f"({hi_y.std(ddof=1) / hi_y.mean():.6f})")
else:
    print("NOT  PVGIS CSV dosyası bu klasörde yok; CSV'den yeniden hesaplama testleri atlandı")
# --- HOCA DEĞERLENDİRMESİ (Aralık 2026) REVİZYONLARI ---
kontrol("KDV_ORANI = 0,20 ve kodda sabit 1.20 bölmesi yok", g.KDV_ORANI == 0.20 and "/ 1.20" not in src)
kontrol("Kamu gerçekçi: CAPEX = VC2 CAPEX × 1,20", abs(rg["capex_toplam"] - 1_282_006.85 * 1.2) < 0.05 and rg["kdv_orani"] == 0.20,
        f"({rg['capex_toplam']:,.2f})")
kontrol("Kamu gerçekçi: 1. yıl OPEX = 32.278 × 1,20", abs(rg["opex_y1"] - 32_278 * 1.2) < 1e-6)
kontrol("Mutabakat modunda KDV yok", r["kdv_orani"] == 0.0 and abs(r["capex_toplam"] - 1_282_006.85) < 0.01)
rtc = g.simulasyon_hesapla(kwp=g.CAP_FULL, panels=g.PANEL_FULL, is_modeli="ticari", vergi_orani=0.25)
kontrol("Ticari: KDV hariç maliyet ve öz tüketim 0,1000 €/kWh", rtc["kdv_orani"] == 0.0
        and abs(rtc["yillik"]["tasarruf"][0] - g.ESOLAR_FULL * 0.10) < 1e-6, f"({rtc['yillik']['tasarruf'][0]:,.2f})")
kontrol("Ticari: öz kaynak iskontosu r = i (borçsuz)", rtc["iskonto_eff"] == 0.075)
kontrol("Ticari DA NBD ≈ 609.956 €", abs(rtc["nbd"] - 609_955.66) < 0.5, f"({rtc['nbd']:,.2f}, İKO_VS %{rtc['ivo']*100:.2f})")
res_ = g.simulasyon_hesapla(kwp=g.CAP_FULL, panels=g.PANEL_FULL, is_modeli="esco", vergi_orani=0.25)
kontrol("ESCO: yatırımcı PPA geliri KDV hariç (0,100/1,20)", abs(res_["yillik"]["ppa"][0] - g.ESOLAR_FULL * 0.10 / 1.2) < 1e-6)
kontrol("ESCO: ETÜ tasarrufu BD = 322.891 €", abs(res_["univ_nbd"] - 322_890.83) < 0.5, f"({res_['univ_nbd']:,.2f})")
ya_ = g.invertor_yenileme_vergi_analizi(112000, 8, 19000, 2200, 0.05, 0.25, 0.075, 12)
kontrol("İnvertör vergi analizi öz kaynak SM kullanır", ya_["i_vs"] == 0.075)
kontrol("Kodda SM_VS / i(1−t) kalıntısı yok", "SM_VS" not in src and "(1.0 - vergi_orani)" not in src and "(1 - ref_vergi_orani)" not in src)
kontrol("Tribün notu 'göçme riski' iddiasını içermez", "göçme" not in src)
kontrol("2025 aylık faturalar toplamı 3.900.708 kWh", sum(g.FATURA_2025_AYLIK) == 3_900_708)
kontrol("Aylık E_User toplamı 2.073.000", sum(g.EUSER_AYLIK) == 2_073_000)
kontrol("Aylık VC2 E_Solar toplamı = 1.260.624", sum(g.ESOLAR_AYLIK_VC2) == 1_260_624)
es1, eu1 = g.aylik_olcekli_oz_tuketim(1.0)
kontrol("Ölçekli yük: tam kampüs öz tüketimi > VC2 (ihtiyatlı baz)", es1 > g.ESOLAR_FULL and eu1 == 3_900_708, f"({es1:,.0f} kWh)")
rf = g.simulasyon_hesapla(kwp=g.CAP_FULL, panels=g.PANEL_FULL, yuk_profili="fatura2025")
kontrol("Ölçekli yük senaryosunda NBD baz senaryodan yüksek", rf["nbd"] > rg["nbd"], f"({rf['nbd']:,.0f} €)")
for em in (1_380_000.0, 1_600_000.0):
    re_ = g.simulasyon_hesapla(kwp=g.CAP_FULL, panels=g.PANEL_FULL, emax=em)
    kontrol(f"E_maks = {em:,.0f}: κ yeniden kalibre, tam kampüs E_Solar değişmez", abs(re_["esolar_y1"] - g.ESOLAR_FULL) < 1e-6)
try:
    g.k_sat_hesapla(1_200_000.0); kontrol("E_maks ≤ E_Solar hata verir", False)
except ValueError:
    kontrol("E_maks ≤ E_Solar hata verir", True)
ko_ = g.koalisyon_degerleri(g.tum_binalar and [g.tum_binalar[b]["kwp"] for b in g.UYGUN_BINALAR],
                            [g.tum_binalar[b]["panel"] for b in g.UYGUN_BINALAR], bess_kwh=0.0)
yo_ = g.yakin_optimum_kumeler(ko_, 650_000, 0.01)
kontrol("Yakın optimum: en iyi küme listede ve tüm kümeler eşik üstünde",
        yo_["sayi"] >= 1 and (yo_["liste"]["NBD (€)"] >= yo_["esik"] - 1e-6).all() and abs(yo_["liste"]["NBD (€)"].iloc[0] - yo_["en_iyi_nbd"]) < 1e-6,
        f"({yo_['sayi']} küme)")
bk_ = g.bess_aylik_cevrim_kontrolu(1000.0)
kontrol("BESS aylık kontrol: 1 MWh'te aylık ortalamalar bağlayıcı değil (≥ 300)", bk_["yillik_ust_sinir"] >= 300)
kontrol("BESS aylık kontrol: 3 MWh'te üst sınır < 300", g.bess_aylik_cevrim_kontrolu(3000.0)["yillik_ust_sinir"] < 300)
kb_sma = g.karbon_bilancosu(rg, 0, inv_lce_kg_per_kw=g.INV_LCE_SMA_KG_PER_KW)
kontrol("İnvertör LCE çapraz kontrolü (SMA 903 kg/150 kW) toplam LCE'yi < %0,2 değiştirir",
        abs(kb_sma["toplam_lce"] - kb["toplam_lce"]) / kb["toplam_lce"] < 0.002, f"({kb_sma['toplam_lce']:,.2f} t)")
kontrol("E_maks aralığının alt ucunda başlangıç eğimi ≤ 0,95",
        g.E_MAKS_ARALIK[0] * g.k_sat_hesapla(g.E_MAKS_ARALIK[0]) / g.GEN_FULL <= 0.95)
print("TOPLAM HATA:", hata)
