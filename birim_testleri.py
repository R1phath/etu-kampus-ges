"""Birim testleri: streamlit arayüzü olmadan çekirdek fonksiyonlar (AppTest'ten bağımsız)."""
import sys, types, math, numpy as np
sys.argv = ["x"]
# Modülü arayüz kodu çalışmadan içe aktarmak için yalnızca 'ARAYÜZ' başlığına kadar olan kısmı yürüt
src = open("/home/claude/kampus_ges_kds.py", encoding="utf-8").read()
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
print("TOPLAM HATA:", hata)
