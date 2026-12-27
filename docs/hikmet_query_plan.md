# 20 kişisel sorgu — veri sağlandığında doldurulacak plan

Eski geliştirme verisine dayanan sorgu metinleri ve hedef ID'ler tamamen
iptal edildi. Aşağıdaki dağılım görev planına aittir, nihai veri içeriği
değildir.

| ID | Tip | Alt tip |
|---|---|---|
| q21–q26 | lexical | — |
| q27–q29 | semantic | synonym |
| q30–q33 | semantic | no_overlap |
| q34–q40 | constrained | — |

Nihai izinli veri kaynağı belirlendikten sonra sorguları gerçek, çeşitlilik
gösteren belgeler üzerinden Hikmet inceleyip yazacaktır. Semantic sorgularda
hedef ID, izinli donmuş korpustan gelir ve qrels yerine geçmez. No_overlap
kontrolleri Enes'in gerçek analyze fonksiyonuyla hem snowball hem prefix5
modunda, hedef belgenin bütün parçaları üzerinde yapılır. 99 çift bağımsız
kör puanlama aşamasına kadar etiketlenmez.
