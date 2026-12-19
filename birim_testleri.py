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

kb = g.karbon_bilancosu(r, 0)
kontrol("Kapsam 2 + veriş = brüt", abs(kb["kapsam2_azaltim"] + kb["veris_onlenen"] - kb["brut_onlenen"]) < 1e-6)
uret = sum(r["yillik"]["uretim"]) * g.SEBEKE_EMISYON / 1000
kontrol("BESS yokken brüt = üretim × EF", abs(kb["brut_onlenen"] - uret) < 1e-6, f"({kb['brut_onlenen']:,.1f} t)")
kontrol("Kapsam 2 payı = E_Solar/GEN", abs(kb["kapsam2_pay"] - g.ESOLAR_FULL / g.GEN_FULL) < 1e-9, f"({kb['kapsam2_pay']:.4f})")
kontrol("Öğrenci başına 25 yıl net", abs(kb["ogr_t_25_net"] - kb["net_onlenen"] / 5945) < 1e-12)
rb = g.simulasyon_hesapla(inv_yenileme_modu="gercek", **{**taban, "bess_kwh": 1000.0})
kbb = g.karbon_bilancosu(rb, 1000.0)
kayip = sum(rb["yillik"]["uretim"]) - sum(a + b for a, b in zip(rb["yillik"]["esolar"], rb["yillik"]["egrid"]))
kontrol("BESS ile önlenen emisyon batarya kaybı kadar düşer", kayip > 0 and abs(sum(rb["yillik"]["uretim"]) * g.SEBEKE_EMISYON / 1000 - kbb["brut_onlenen"] - kayip * g.SEBEKE_EMISYON / 1000) < 1e-6,
        f"(kayıp {kayip:,.0f} kWh)")

s1 = g.sosyal_nbd(r, kb, 50, yekg_fiyati=0.5, mod="karbon")
s0 = g.sosyal_nbd(r, kb, 50, yekg_fiyati=0.5, mod="yekg")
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
kontrol("Baz (gerçekçi) NBD değişmedi = 1.318.075 €", abs(rg["nbd"] - 1_318_075.06) < 0.5, f"({rg['nbd']:,.2f})")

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
print("TOPLAM HATA:", hata)
