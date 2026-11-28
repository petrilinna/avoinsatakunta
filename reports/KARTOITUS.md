# Avoin Satakunnan siirtokartoitus

Kartoituspäivä 28.11.2026. Lähteenä käytettiin julkista WordPress-sivustoa. XML-sivukartat ja REST vastasivat ilman kirjautumista. REST sisältää myös tyhjiä taksonomiatermejä ja tiedostotietueita, joiden julkaisuyhteyttä ei voi päätellä pelkän API-tietueen perusteella. [Etusivu](https://www.avoinsatakunta.fi/) · [XML-sivukartta](https://www.avoinsatakunta.fi/wp-sitemap.xml) · [REST](https://www.avoinsatakunta.fi/wp-json/)

| Sisältö | XML | REST |
| --- | ---: | ---: |
| Sivut | 74 | 74 |
| Artikkelit | 127 | 127 |
| Kategoriat | 24 | 25 |
| Avainsanat | 512 | 572 |
| Kirjoittajat | 6 | 8 |
| Media | – | 507 luettua tietuetta |
| Tapahtumat | – | 2 The Events Calendar -rajapinnasta |

Mediakokoelman REST-otsake ilmoitti 508 tietuetta. Sivutettu julkinen lista palautti 507 eri tietuetta. Aineistot valitaan julkisilla sivuilla olevista tiedosto- ja resurssiviitteistä. Inventaario säilyttää REST-tietueet tarkastettaviksi. Tapahtuma-API:n oletushaku tulevista tapahtumista palautti nolla tulosta. Aikaväliin rajatusta historiasta löytyi kaksi UCPori Klubi Online -tapahtumaa vuosilta 2020 ja 2021. [Mediarajapinta](https://www.avoinsatakunta.fi/wp-json/wp/v2/media?per_page=1) · [Tapahtumarajapinta](https://www.avoinsatakunta.fi/wp-json/tribe/events/v1/events?start_date=2000-01-01&end_date=2026-11-28)

## Rakenne

- Päävalikko sisältää etusivun, avoimen datan, avoimen verkkokoulutuksen, maatalouden, hankkeet, yhteystiedot ja Live-sivun. Alavalikot linkittävät sekä sivuihin että kategorioihin. [Etusivu](https://www.avoinsatakunta.fi/)
- Hankkeet-valikon ylimmällä tasolla ovat DIGI2, TEMOTERO sekä PeltoAI & BioEväät. Päättyneiden hankkeiden listassa ovat Ajatar, APILTA, Avaras, ICT4LC, Kasku, KAMU, KIEMI, MIKÄ DATA, Sattuko, Tapahtumien digiloikka ja VEKOLI. Osa hankkeisiin liittyvistä julkaisuista on lisäksi omissa kategorioissaan, kuten SeIntS. [Hankkeet](https://www.avoinsatakunta.fi/hankkeet/) · [Kategorioiden REST-luettelo](https://www.avoinsatakunta.fi/wp-json/wp/v2/categories?per_page=100)
- Arkistot sisältävät kategoria-, avainsana- ja kirjoittajanäkymät, vuosien, kuukausien ja päivien arkistot sekä sivutetut luettelot. Osoitteet kuten `/page/10/?cat=-1` käyttävät WordPress-kyselyparametria. Siirtotyökalu käyttää näille staattista reittiä ja säilyttää vanhan osoitteen JavaScript-ohjauksella. [Tietovarannot](https://www.avoinsatakunta.fi/category/data/) · [Avainsana-arkisto](https://www.avoinsatakunta.fi/tag/api/) · [Kirjoittaja-arkisto](https://www.avoinsatakunta.fi/author/aetelaah/) · [Sivutettu arkisto](https://www.avoinsatakunta.fi/page/10/?cat=-1)
- Julkiset tiedostot käyttävät yleensä vuosittaisia `/wp-content/uploads/`-polkuja. Sivusto viittaa kuviin usealla resoluutiolla ja aineistoihin kuten PDF, MP4, CSV, ZIP sekä Office-tiedostoihin. Esitysten ja tutkimusaineistojen kopiot pidetään alkuperäisissä poluissa. [PDF-esimerkki](https://www.avoinsatakunta.fi/wp-content/uploads/2015/11/Ismo_AvoinData.pdf) · [DIGI2](https://www.avoinsatakunta.fi/digi2/)

## Ulkoiset palvelut

| Palvelu | Havainto ja siirron vaikutus |
| --- | --- |
| Google Maps | Testailua-sivun Porin kartta on iframe. Porin kartta on vaihdettu avaimettomaan upotusosoitteeseen. Se vastasi HTTP 200 ja palautti Porin kartan HTML:n. |
| Paikkatietoikkuna, OpenStreetMap ja Porin palvelukartta | Otoksessa linkit vastasivat HTTP 200. Porin osoite ohjasi ArcGIS Experience -palveluun. |
| Porin vanha CityEngine-näkymä | Linkki ohjasi Esrin ilmoitukseen katselimen poistumisesta. Historiallisen 3D-kartan tilalle tarvitaan vastaava näkymä, jos karttaa tarvitaan edelleen. |
| OpenWeather, Peltodata ja WeatherLink | OpenWeather-linkki sekä Peltodata- ja WeatherLink-upotusten otokset vastasivat HTTP 200. Upotusten yhteys palveluihinsa säilyy. |
| YouTube | Upotuksia löytyi esimerkiksi Live-sivulta ja tapahtuma-arkistosta. Ympäristön välityspalvelin hylkäsi videotoiston tarkistuspyynnön. |
| Messis | Tapahtumakalenterin upotus ohjasi palvelun etusivulle. Samalla osoitteella ei näkynyt alkuperäistä upotusnäkymää. |
| Webropol | Kyselyupotus ohjasi kirjautumiseen ja palautti `X-Frame-Options: SAMEORIGIN`. Toimiva kysely tarvitsee uuden julkisen osoitteen. |
| Linked Events ja paikkatietorajapinnat | Sivusto linkittää esimerkiksi Helsingin, Espoon ja Turun tapahtumarajapintoihin sekä paikkatietoaineistoihin. Kartoitus käsittelee sisältölinkit erillään sivuston tarvitsemista upotuksista. |

[Porin palvelukartta](https://palvelukartta.pori.fi/) · [Esrin poistumisilmoitus](https://doc.esri.com/en/arcgis-online/latest/reference/cityengine-web-viewer-app-retirement.html) · [Tapahtumien digiloikka](https://www.avoinsatakunta.fi/category/tapahtumiendigiloikka/) · [Sää](https://www.avoinsatakunta.fi/saa/) · [Peltodata](https://www.avoinsatakunta.fi/peltodata/) · [Live](https://www.avoinsatakunta.fi/live/)

## WordPressin palvelintoiminnot

| Toiminto | Staattisen version käsittely |
| --- | --- |
| Sivustohaku | WordPressin hakulomakkeet osoittavat paikalliseen suomenkieliseen hakuun. `/?s=hakusana` ohjataan siihen. |
| Kalenteri | Julkiset tapahtumasivut ja valitut kalenterinäkymät kopioidaan. Päivä- ja kuukausiselaus, tapahtumahaku, kalenteritilaukset ja live-päivitykset tarvitsevat ulkoisen kalenteripalvelun, jos niille on käyttöä. |
| Lomakkeet, kyselyt ja kommentointi | WordPressiin lähettävät arkistoidut lomakkeet näytetään pois käytöstä. Uudet lähetykset, äänestykset ja kommentit tarvitsevat erillisen toiminnon. |
| Sähköpostilla avattavat lataukset | WordPressin Email Before Download -toiminto tarvitsee uuden palvelun, jos lataus halutaan edelleen avata lomakkeella. Suoraan julkaistut tiedostot kopioidaan viitteiden perusteella. |
| Salasanasuojattu sivu | Julkinen salasanaeste havaittiin kartoituksessa. Sivun suojattua sisältöä ei ollut julkisessa vastauksessa. |
| RSS ja WordPress API | Pääsyötteet ovat staattisia otoksia. Taksonomiakohtaiset automaattisesti ilmoitetut syötteet ja WordPressin kirjoittavat rajapinnat tarvitsevat käyttötarpeen mukaan uuden toteutuksen. |
| Analytiikka | Lähdesivuston Google Analytics– ja MonsterInsights-skriptit poistetaan kopiosta. Ulkoiset upotukset käyttävät palveluntarjoajiensa omia käytäntöjä. |

Koneellinen luettelo sivuista, URL-poluista, resurssien tyypeistä, upotuksista ja lähteessä puuttuvista kohteista löytyy tiedostoista [wordpress.json](wordpress.json) ja [mirror.json](mirror.json). Tarkistetut paikalliset viitteet ja mahdolliset ankkurivaroitukset ovat tiedostossa [link-check.json](link-check.json).

## Kopio ja tarkistukset

- Kopio sisältää 1 082 peilattua HTML-näkymää, kaksi RSS-otosta ja 1 079 paikallista resurssia. Kaikki RESTin 74 sivua ja 127 artikkeliosoitetta löytyvät suoraan tai ohjauksen kautta. Resursseihin sisältyy 175 PDF-tiedostoa ja kaksi paikallista MP4-videota. Aineiston koko on noin 638 Mt. Suurin tiedosto on noin 22,7 MiB. Pagesin tai Gitin kokoraja ei edellytä tiedostojen siirtoa GitHub Releasesiin.
- Sisältövertailu löysi kolme tavutasolla identtistä kuvaryhmää ja noin 129 KiB mahdollisia säästöjä. Nykyiset tiedostopolut säilytettiin. Julkisesti linkitetyistä lähteistä kopioitiin 378 RESTissä listattua mediatiedostoa. Koko REST-medialista ja viitettä vailla olevat ehdokkaat ovat inventaariossa. cPanelin liittäminen testattiin erillisillä testitiedostoilla.
- Kahden puuttuvan pienoiskuvan viitteet muutettiin osoittamaan alkuperäiskuviin. Kahden väärään hakemistoon osoittaneen PDF-viitteen polku korjattiin. KIEMI-julkaisun viallinen viite osoittaa nyt Tampereen yliopiston julkaisuarkistoon. [KIEMI-julkaisu](https://trepo.tuni.fi/handle/10024/221132)
- Luettelossa on edelleen 54 lähteessä 404:n tai tyhjän vastauksen palauttavaa viitettä. Kopion tiedosto- ja linkkitarkistus löysi 0 paikallista tiedostovirhettä ja 38 ankkurivaroitusta. Niihin kuuluu kalenterivientejä, vanhoja sisältöosoitteita ja arkistoidun Form Maker -tyylin puuttuvia resursseja. `mirror.json` näyttää viitteiden lähtösivut. `link-check.json` erottaa paikallisen kopion tiedostovirheet ankkurivaroituksista.
- Chromiumissa testattiin yhdeksän näkymää 390 ja 1 440 pikselin leveyksillä sekä projektipolussa `/avoinsatakunta/` että verkkotunnuksen juuressa. Testi kattoi valikon, haun, arkistot ja vanhat osoitteet. Ulkoiset palvelut tarkistettiin erillisellä HTTP-otoksella, jonka havainnot ovat tiedostossa [external-probes.json](external-probes.json). [Selaintestin tulokset](browser-check.json)
