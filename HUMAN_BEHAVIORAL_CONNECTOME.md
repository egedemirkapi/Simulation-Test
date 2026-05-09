Human Behavioral Connectome

Ege Demirkapı | March 2026 | Phase 1 Draft

---

Layer 1: Demographic Foundation

Source: TÜİK census data, World Bank

| Parameter | Type | Range | Source |
|---|---|---|---|
| age | int | 18-85 | TÜİK population pyramid |
| gender | categorical | M/F/NB | TÜİK |
| income_quintile | int | 1-5 | TÜİK Household Budget Survey |
| education_level | categorical | primary/secondary/university/postgrad | TÜİK education statistics |
| urban_rural | categorical | urban/rural/peri-urban | TÜİK settlement data |
| household_size | int | 1-8+ | TÜİK household surveys |
| employment_status | categorical | employed/unemployed/informal/retired/student | TÜİK labor force surveys |

Calibration: Iterative Proportional Updating (Embury et al. 2024, San Diego). GA optimization (Grundetjern/Agder): behavioral accuracy optimize edildiğinde income alignment %51.1 iyileşti, ekstra effort harcamadan.

---

Layer 2: Cognitive-Economic Parameters

Source: Kahneman & Tversky 1992, cross-cultural replications

| Parameter | Symbol | Baseline | Variation | Source |
|---|---|---|---|---|
| Loss aversion | λ | 2.25 | 1.0-4.0 | Tversky & Kahneman 1992; Walasek et al. 2024 |
| Value function (gains) | α | 0.88 | 0.5-1.0 | Tversky & Kahneman 1992 |
| Value function (losses) | β | 0.88 | 0.5-1.0 | Tversky & Kahneman 1992 |
| Probability weighting (gains) | γ | 0.61 | 0.3-1.0 | Tversky & Kahneman 1992 |
| Probability weighting (losses) | δ | 0.69 | 0.3-1.0 | Tversky & Kahneman 1992 |
| Time discount | β,δ | β≈0.7, δ≈0.99 | Young/low-income daha present-biased | Laibson 1997 |
| Cognitive load | — | System 1/2 switch | Stress altında System 1'de kalır | Kahneman 2011 |

λ=2.25 population average. Krizde loss aversion artar. Düşük gelirli bireylerde λ daha yüksek. 53 ülke cross-cultural çalışmasında ülke düzeyinde anlamlı varyasyon bulunmuş (Rieger et al. 2017).

Agent bir kayıp içeren seçenekle karşılaştığında (mesela "birikimlerini harca ve taşın" vs "kal ve risk al"), value function parametreleri kararı belirliyor. Yüksek λ olan agent elindekini daha uzun tutar, objektif risk yüksek olsa bile. Bu prompt engineering değil, matematiksel kısıt.

---

Layer 3: Personality & Emotional State

Source: Big Five / OCEAN (Costa & McCrae 1992), emotional contagion literature

| Parameter | Range | Crisis Relevance | Source |
|---|---|---|---|
| Openness | 1-5 | Yüksek O: novel coping strategies'e açık | Costa & McCrae 1992 |
| Conscientiousness | 1-5 | Yüksek C: resmi talimatlara daha uyumlu | Costa & McCrae 1992 |
| Extraversion | 1-5 | Yüksek E: daha fazla sosyal bilgi toplama, güçlü contagion | Costa & McCrae 1992 |
| Agreeableness | 1-5 | Yüksek A: kaynak paylaşımında daha kooperatif | Costa & McCrae 1992 |
| Neuroticism | 1-5 | Yüksek N: daha hızlı panik, düşük stres eşiği | Costa & McCrae 1992 |
| Emotional state | 0.0-1.0 | Dinamik, stimulus ve contagion'a göre değişir | Weber-Fechner model (2025) |
| Emotional sensitivity | 0.1-1.0 | Başkalarının paniği ne kadar hızlı etkiler | Personality-based models |

Emotional contagion (Weber-Fechner prensibi):
```
ΔE_i = sensitivity_i * log(1 + Σ(E_neighbors) / n_neighbors) * stimulus_intensity
```
Basitleştirilmiş implementasyon. Prototip geliştikçe 2025 metro emergency paper'daki denklemlerle refine edilecek.

Literatürden: İlk panik stimulus'unun şiddeti, contagion süresinden daha belirleyici. Kalabalık yoğunluğu contagion'ı amplify ediyor.

---

Layer 4: Social Dynamics & Collective Behavior

Source: Granovetter 1978, Helbing et al. 2000, network science

| Parameter | Value/Range | Controls | Source |
|---|---|---|---|
| Action threshold | 0.0-1.0 (uniform) | Komşuların ne kadarı harekete geçmeli | Granovetter 1978 |
| Network degree | 2-150 (power law) | Sosyal bağlantı sayısı | Dunbar's number |
| Tie strength | 0.0-1.0 | Güçlü bağ (aile) vs zayıf bağ | Granovetter 1973 |
| Social influence weight | 0.0-1.0 | Başkalarının davranışı vs kendi değerlendirmesi | ASSOCC (de Mooij et al. 2023) |
| Information trust | 0.0-1.0 | Resmi kaynaklara vs sosyal ağa güven | Crisis communication lit. |
| Herd behavior coefficient | 0.0-1.0 | Çoğunluğu takip etme eğilimi, stresle artar | Helbing nervousness param. |

Granovetter cascade: Agent i'nin eşiği θ_i var. Komşuların harekete geçme oranı >= θ_i olunca agent da harekete geçiyor. Uniform [0,1] dağılımda tek bir instigator (θ≈0) full cascade başlatabiliyor. Sosyal medya ağ yapısını değiştirip bilgi (ve panik) diffusion'ını hızlandırıyor.

Helbing social force (fiziksel kalabalık):
```
F_drive = m * (v_desired * direction - v_current) / τ
F_repulsive = A * exp((r_ij - d_ij) / B)
```
m=80kg, τ=0.5s (normal) / 0.1s (panik), v₀=1m/s / 5m/s, A=2000N, B=0.08m

---

Layer 5: Experiential / Trauma Parameters

Source: Teutloff 2024, crisis psychology, ACLED/GDELT

Bu katman bizi rakiplerden ayırıyor. Aaru ve Simile'de bu yok.

| Parameter | Type | Range | Models | Source |
|---|---|---|---|---|
| crisis_exposure_count | int | 0-5+ | Kaç büyük kriz yaşamış | Agent biography |
| crisis_type_experienced | set | economic, conflict, natural_disaster, pandemic | Hangi kriz türleri | ACLED categories |
| trauma_resilience | float | 0.0-1.0 | Dayanıklılık (deneyim: sertleşme veya kırılganlık) | Crisis psychology |
| trust_erosion | float | 0.0-1.0 | Kurumsal başarısızlık -> düşük güven | 2001 Turkey crisis lit. |
| economic_memory | float | 0.0-1.0 | Birikimleri silinmiş -> aşırı loss aversion | Behavioral economics |
| adaptation_speed | float | 0.1-1.0 | Yeni bilgiye uyum hızı | Cognitive flexibility |

Teutloff (2024) 15 gerçek girişimci ile 35 synthetic persona'yı karşılaştırdı:

Convergent: LLM agent'lar "commitment signals" ve trust barrier'ları doğru yakalıyor.
Partial overlap: Aynı endişe, farklı çerçeveleme. Parametre tuning ile çözülebilir.
Human-only: LLM agent'lar relational capital (ilişkiyle kurulan güven) ve moonshot skepticism (geçmiş başarısızlıklardan örüntü tanıma) yakalayamıyor. Kritik boşluk, explicit parametrelenmeli.
Synthetic-only: LLM agent'lar false positive amplification (pozitif sinyalleri abartma) ve trauma blind spots (geçmiş başarısızlıkları atlama) gösteriyor. Kriz simülasyonunda tehlikeli: agent'lar gerçekçi olmayan iyimserlik gösterebilir.

2001 Türkiye ekonomik krizini (GSMH $201B -> $148B) veya 2022 enflasyon spike'ını (%85.5 peak CPI) yaşamış biri farklı davranıyor:
- Yüksek λ: varlıkları aşırı koruma
- Düşük kurumsal güven: "bu sefer farklı" demiyor
- Hızlı kriz tepkisi: deneyimden örüntü tanıma
- Ama: travma işlenmemişse donma/felç olabilir
- Ve: relational capital kimi dinlediğini belirliyor (aile > hükümet)

Evrimsel psikoloji profesörünün tanımlayacağı katman. Parametre kategorileri belli, profesör hangilerinin load-bearing olduğunu ve published değerlerini sağlayacak.

---

Layer 6: Needs & Motivation (Decision Engine)

Source: ASSOCC (de Mooij et al. 2023), Maslow, Self-Determination Theory

| Need | Decay Rate | Crisis Priority | Satisfies |
|---|---|---|---|
| Physical safety | fast | 1, her şeyi override eder | Evacuate, shelter |
| Financial security | slow | 2 (economic crisis) | Protect savings, secure income |
| Belonging / social | medium | 3, family > friends > strangers | Stay with family, check neighbors |
| Compliance | variable | Kriz uzadıkça azalır | Follow official instructions |
| Health | medium | Visible illness/injury ile yükselir | Seek medical help |
| Autonomy | slow | Prolonged restriction ile yükselir | Resist rules, seek alternatives |

Water tank model (ASSOCC): Her ihtiyacın bir "tankı" var, zamanla boşalıyor. Agent en boş tankı doldurmaya çalışıyor. Krizde safety tankı anında boşalıyor -> her şeyi override ediyor (sinek escape circuit'inin tüm davranışı override etmesi gibi). Kriz stabilize oldukça diğer ihtiyaçlar ortaya çıkıyor.

Fly experiment paraleli:
- Fly: ESCAPE > GROOM > FEED > WALK
- Human: SAFETY > FINANCIAL > BELONGING > COMPLIANCE > AUTONOMY
- Aynı mimari. Aynı constraint logic. Farklı parametreler.

---

Decision Pipeline

```
STIMULI (senaryo eventi)
    |
PERCEPTION (cognitive load, emotional state, information trust ile filtrelenir)
    |
EVALUATION (prospect theory: V(x) = x^α gains, -λ(-x)^β losses)
    |
SOCIAL INFLUENCE (Granovetter threshold: harekete geçiyor muyum?)
    |
NEED PRIORITIZATION (hangi tank en boş?)
    |
ACTION (agent'ın output'u)
    |
FEEDBACK (eylem ortamı değiştirir -> yeni stimuli)
```

Her katman bir sonrakini kısıtlıyor. Bu "bir yanıt generate et" değil, "bilimsel pipeline'dan geçirerek bir yanıt hesapla." LLM'in rolü output'u doğal dilde ifade etmek ve edge case'leri handle etmek, karar matematiksel olarak kısıtlı.

---

Validation

Tier 1 - Published behavioral benchmarks:
- Loss-averse choice in 50/50 gambles: ~%70 reject (Kahneman & Tversky 1992)
- Panic contagion: Weber-Fechner logarithmic curve (Metro emergency 2025)
- Compliance decay: Kriz uzadıkça azalır (ASSOCC water tank, de Mooij et al. 2023)
- Migration response: 2001 Turkey internal displacement patterns (TÜİK)
- Herd behavior: Uniform [0,1] distribution ile cascade (Granovetter 1978)

Tier 2 - External ground truth:
- TÜİK census + Household Budget Survey (data.tuik.gov.tr, open)
- ACLED conflict/displacement data (acleddata.com, academic access)
- GDELT global event database (gdeltproject.org, open)
- CrisisNLP/CrisisMMD: 16,000+ labeled crisis tweets (crisisnlp.qcri.org, open)
- Turkey 2001 crisis literature (Cambridge Core, ILO reports)
- Turkey 2022 inflation data, 85.5% peak CPI (TÜİK)

Tier 3 - Cross-validation (Embury method):
Simülasyon çalıştır, output dağılımlarını kalibrasyon için KULLANILMAMIŞ bağımsız veriyle karşılaştır. Economic shock altındaki agent'lar TÜİK internal migration verisine uyuyorsa -> validation geçti. Uymuyorsa -> parametreleri recalibrate et.

---

GA Calibration Pipeline (Agder/Grundetjern)

1. N agent'ı published range'ler içinde rastgele parametre değerleriyle initialize et
2. Senaryo çalıştır (mesela "TL bir gecede %50 değer kaybetti")
3. Output davranışları ölç (flight rate, compliance rate, spending changes)
4. Ground truth ile karşılaştır (TÜİK, ACLED, published literature)
5. FITNESS = Σ |simulated_i - ground_truth_i|² (minimize)
6. Genetic algorithm: top %20 select, crossover, mutate
7. 50-100 generation tekrarla
8. Sonuç: gerçekçi davranış üreten parametre konfigürasyonları

Agder sonucu: accuracy %60.4 -> %78.5. Income alignment %51.1 iyileşti, side effect olarak.

---

Scope

- Geleneksel ABM inşa etmiyoruz. LLM agent'ları bu parametre mimarisiyle kısıtlıyoruz.
- Deterministik prediction iddia etmiyoruz. İddiamız: constrained agent'lar unconstrained'lerden istatistiksel olarak daha gerçekçi davranış dağılımları üretiyor.
- Profesörün yerini almıyoruz. Bu doküman mimariyi tanımlıyor, profesör hangi parametrelerin load-bearing olduğunu ve published değerlerini sağlıyor.
- Birey simüle etmiyoruz. Popülasyon düzeyinde davranış dağılımları simüle ediyoruz.

---

Competitor Comparison

| Dimension | Biz | Aaru ($1B) | Simile ($100M) | MiroFish (OSS) |
|---|---|---|---|---|
| Parameter source | Published lit. + GA calibration | Census + voter files + sentiment | 2hr qualitative interviews (1,052) | "Independently generated" |
| Crisis capability | Core focus, 6-layer connectome | Not designed for crisis | Not designed for crisis | No scientific grounding |
| Validation | Embury cross-validation + benchmarks | 90% median corr. on EY survey | 85% on GSS | None published |
| Biological grounding | Prospect theory + evo psych + crisis psych | Personality vectors (unspecified) | Interview-derived memory | None |
| Trauma modeling | Explicit Layer 5 | None | Depends on interview | None |
| Reproducible | Parameter architecture published | Proprietary | Proprietary | OSS code, no framework |

---

Next Steps

1. Profesör toplantısı: Bu mimariyi sun. "Layer 5 parametrelerinden hangileri load-bearing? Trauma resilience için published değerler var mı?" Profesörün challenge etmesini ve refine etmesini sağla.
2. Minimum viable simulation: Tek senaryo (mesela "TL %30 değer kaybetti"). Layer 1-4 implement et. Constrained vs free karşılaştır. Fly experiment yapısı.
3. GA calibration pilot: Turkey 2022 enflasyon verisini (TÜİK) ground truth olarak kullan. GA-calibrated agent'lar gerçekte olan behavioral shift'i reproduce edebiliyor mu?
4. Vertical karar: Demo hangi senaryo olacak? Defense, insurance, market research? Mimari üçünü de destekliyor ama demo seçimi funding pitch'i belirliyor.

---

References

Tversky, A. & Kahneman, D. (1992). Advances in Prospect Theory. Journal of Risk and Uncertainty, 5, 297-323.
Walasek, L. et al. (2024). A meta-analysis of loss aversion in risky contexts. Journal of Economic Psychology.
Rieger, M. O. et al. (2017). Estimating CPT parameters from an international survey. Theory and Decision, 82(4).
Costa, P. T. & McCrae, R. R. (1992). Revised NEO Personality Inventory professional manual.
Granovetter, M. (1978). Threshold Models of Collective Behavior. American Journal of Sociology, 83(6).
Helbing, D. et al. (2000). Simulating dynamical features of escape panic. Nature, 407.
Helbing, D. & Molnar, P. (1995). Social Force Model for Pedestrian Dynamics. Physical Review E, 51.
de Mooij, J. et al. (2023). A framework for modeling human behavior in large-scale agent-based epidemic simulations. SIMULATION.
Grundetjern, H. et al. (2025). Synthetic Personas: Enhancing Demographic Representation Using LLMs and GAs. University of Agder.
Embury, A. et al. (2024). Detecting Synthetic Population Bias.
Teutloff, D. (2024). Synthetic Founders: AI-Generated Social Simulations.
Chapuis, K. & Taillandier, P. Synthetic Population Generation: A Review.
Kahneman, D. (2011). Thinking, Fast and Slow. Farrar, Straus and Giroux.
Laibson, D. (1997). Golden Eggs and Hyperbolic Discounting. Quarterly Journal of Economics.
Weber-Fechner emotional contagion (2025). Analyzing Crowd Emotional Contagion in Metro Emergencies. Applied Sciences, 15(3).
Fletcher, H. & Aunger, R. (2024). Understanding Mass Panic. Journal of Applied Social Science.
Wiedemann, A. et al. (2020). A network-based microfoundation of Granovetter's threshold model. Scientific Reports.
