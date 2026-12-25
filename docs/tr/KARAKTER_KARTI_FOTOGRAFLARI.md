# Karakter kartı için fotoğraflar

*English: [../CHARACTER_CARD_PHOTOS.md](../CHARACTER_CARD_PHOTOS.md) · Deutsch: [../de/CHARAKTERKARTE_FOTOS.md](../de/CHARAKTERKARTE_FOTOS.md)*

[Karakter kartı](../CHARACTER_CARDS.md), bir kişinin her sahnede aynı görünmesini sağlar. Kart ancak yapıldığı fotoğraf kadar
iyi olabilir: Her görseldeki ve her videodaki yüz o fotoğraftan gelir. Bir telefon, bir pencere ve on dakika yeter. Her şey
kendi bilgisayarınızda işlenir, fotoğraflarınız da orada kalır. (Metindeki bağlantılar İngilizce sayfalara gider.)

![Aynı kadının dört fotoğrafı: önden, yarım profil, yandan ve boydan](../images/character-card-photos.jpg)

Bu sayfadaki kadın gerçek değil, fotoğrafları da NVAI-open ile oluşturuldu. Yalnızca buna izin veren kişilerin
fotoğraflarını kullanın.

## Dört fotoğraf

| | Fotoğraf | Kart bundan ne alır? |
|---|---|---|
| 1 | **Önden, baş ve omuzlar** | yüz; en önemli fotoğraf budur |
| 2 | Yarım profil, yaklaşık 45° dönük | burnun, yanakların ve çenenin biçimi |
| 3 | Yandan | profil, kulak, saç |
| 4 | Önden, boydan, ayakkabılar dahil | kıyafet ve vücut yapısı |

Kart için 1. fotoğraf tek başına da yeter. Ancak orada görünmeyen her şeyi model uydurur: profili, pantolonu, ayakkabıları.
Yalnızca 1. fotoğraftan yapılan kartta bu kadının üzerinde açık mavi bir kot pantolon vardı. Dört fotoğrafla yapılan kartta
ise kendi koyu renk kotunu giyiyor; kıvrılmış paçalar ve yeşil ayakkabılar da 4. fotoğraftaki gibi.

## Nasıl çekilir?

- **Işık:** Pencereden gelen gün ışığını kullanın, ama doğrudan güneş vurmasın. Kişi pencereye doğru baksın, siz de sırtınız
  pencereye dönük durun. Flaş ve tepeden vuran lamba kullanmayın.
- **Kamera:** Telefonun arka kamerasını kullanın, telefonu dik ve göz hizasında tutun. Kişiye fazla yaklaşmayın: 2 m kadar
  uzakta durup 2 kat yakınlaştırın (2x zoom), yoksa burun olduğundan büyük çıkar.
- **Netlik:** Merceği silin, ekranda gözlere dokunun, telefonu sabit tutun. Her fotoğraftan üç dört tane çekin ve büyüterek
  bakın: Kirpikler tek tek görünmeli.
- **Kadraj:** 1, 2 ve 3 numaralı fotoğraflarda baş ve omuzlar. Başın tamamı görünsün, üstünde biraz boşluk kalsın, kadrajda
  başka bir şey olmasın.
- **Yüz:** Ağız kapalı, yüz rahat, iki göz de açık ve objektife bakıyor olsun. Gözlerin önüne saç gelmesin; güneş gözlüğü ve
  şapka olmasın. Kişi filmde normal gözlük takacaksa gözlüğü kalsın; camlarda yansıma kalmayana kadar başını hafifçe çevirsin.
- **Arka plan:** Düz bir duvar; kişi duvarın bir iki adım önünde dursun. Yeşil perde kullanmayın, cildi ve saçları yeşile boyar.
- **Kıyafet:** Kişi filmde ne giyecekse o; dört fotoğrafta da aynı olsun.
- **Güzellik filtresi ve yapay zekâ ile keskinleştirme kullanmayın:** İkisi de yüzü değiştirir. Ekran görüntüsünü değil,
  orijinal dosyayı kullanın.

![İşe yaramayan dört fotoğraf](../images/character-card-photos-mistakes.jpg)

Böyle olmasın: bulanık (1), çok yakından çekilmiş, burun büyük (2), gözlerin önü kapalı (3), yüz çok küçük (4).

## Farkı ne yaratıyor?

![Kadının fotoğrafı ve farklı fotoğraflarından yapılan üç kart](../images/character-card-photos-compare.jpg)

1 numara fotoğrafın kendisi. 2 numara bu fotoğraftan yapılan kartın ana görseli. 3 numara aynı fotoğrafın hafif bulanık
hâlinden, 4 numara yalnızca boydan çekilmiş bir fotoğraftan yapıldı.

- **Yüz büyük olmalı.** Yalnızca boydan fotoğrafla (4) ortaya kadının kendisi değil, sanki bir akrabası çıktı: Benzerlik
  0,90'dan 0,69'a düştü (dört görselin ortalaması, bir yüz tanıma modeliyle ölçüldü; 1,0 aynı görsel demektir). NVAI her
  fotoğrafı, model görmeden önce küçültür. Bu yüzden önemli olan kameranın megapikseli değil, yüzün fotoğrafta ne kadar yer
  kapladığıdır. 1.11.0 sürümünden beri model daha net bir kopya görüyor ve tam boy fotoğrafla 0,80'e ulaşıyor; yakın çekim
  fotoğraf yine de daha iyi.
- **Bulanıklık ayrıntıları götürür.** Yüz aynı kaldı (0,89), ama çiller ve ince çizgiler kayboldu, kadın daha genç görünüyor
  (3).

## Kartı oluşturun

Parantez içinde, düğmelerin İngilizce arayüzdeki adları var.

1. **Oluştur** (Generate) → **Karakter sayfaları** (Character sheets): Bir proje seçin veya oluşturun, ardından
   **＋ Karakter** (＋ Character) düğmesine tıklayın. Adı yazın, **Cinsiyet** (Gender) ve **Yaş (yıl)** (Age in years)
   alanlarını doldurun.
2. **Fotoğraf yükle …** (Upload photo …): Önce 1. fotoğrafı, sonra diğerlerini yükleyin. Sıra önemlidir: NVAI tarifi ilk
   fotoğrafa bakarak yazar ve “Yüzü yeniden hesapla” (Recompute face) için yüzü de o fotoğraftan alır.
3. **Fotoğraftan tarif et** (Describe from the photo) yüzü, saçı ve kıyafeti yazıya döker. Metni okuyup pantolonu ve
   ayakkabıları düzeltin, çünkü ilk fotoğrafta bunlar görünmez.
4. **Ana görsel** (Main image): Oluşturun, önerilere büyüterek bakın ve kişiye en çok benzeyeni seçin. Hiçbiri olmadı mı?
   Yeniden oluşturun; kötü bir kart sonradan daha pahalıya gelir.
5. Ardından **Yakın plan** (Close-up), sonra da sahnelerinizde gereken görünümler.

![Dört fotoğraftan yapılan kart: ana görsel, yakın plan, önden ve profil](../images/character-card-photos-card.jpg)

Bitmiş kart. Saç tokası yalnızca 3., ayakkabılar yalnızca 4. fotoğrafta var; ikisi de karta geçti.

Bir sahnede karta tıklayın; yakın planı ve ana görseli, başlangıç görseli için kendiliğinden kullanılır:
[Karttan başlangıç görseline](../CHARACTER_CARDS.md#from-the-card-to-the-start-image).

## Yalnızca eski fotoğraflar mı var?

Önden çekilmiş en net fotoğrafı seçip baş ve omuzları kapsayacak şekilde kırpın.

Kişi filmde tek bir çekimde mi görünüyor? O zaman en iyi başlangıç görseli fotoğrafın kendisidir, karta gerek yok:
[Fotoğraftan videoya](../PHOTO_TO_VIDEO.md).

## MCP kullanan yapay zekâ ajanları için

`studio_command` ile `character.add`: `kind: "person"`, `facts: {gender, age}`, `refs` olarak da fotoğraflar, önden çekilen en
başta. Ardından `cast_generate` ile `main` rolü; seçimi `ask_user_choice` ile kullanıcıya bırakın, sonra `closeup` ve diğer
görünümler. Her görseli, referans olarak kullanmadan önce büyüterek fotoğrafla karşılaştırın.
