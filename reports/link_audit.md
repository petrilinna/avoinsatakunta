# Avoin Satakunnan tekninen tarkastus

Tarkastus tehtiin 29.11.2026. Vertailukohtana oli repositorion `main`-haara, commit `7adc40a`. Korjaukset kohdistuvat staattiseen julkaisuun.

| Tarkastettu kohde | Ennen | Korjausten jälkeen |
| --- | ---: | ---: |
| HTML-näkymät ja ohjaussivut | 1 087 | 1 087 |
| Paikalliset linkit ja muut URL-viitteet | 174 775 HTML- ja CSS-tarkastuksessa | 167 206 HTML- ja CSS-tarkastuksessa |
| Ulkoiset tarkastetut HTTP-kohteet | 1 512 | 1 307 |
| Sivuston tiedostot | 2 174 | 2 172 |
| Sivuston koko | 638 056 997 tavua | 630 468 583 tavua |
| Paikalliset tiedostovirheet | 0 | 0 |
| Ankkurivaroitukset | 38 | 0 |

Korjatun version laaja tarkastus laski 206 138 viite-esiintymää, joista noin 169 600 oli paikallisia. Niistä 23 389 osoitti ulkoisiin kohteisiin. Samat osoitteet tarkastettiin kerran verkkotasolla. Sosiaalisen median jakopainikkeiden toimintolinkit tunnistettiin erikseen. Niitä ei käynnistetty tarkastuksessa. [Linkkitarkistus ja korjaukset](link_audit.csv) · [Paikallinen tarkistus](maintenance-local.json)

## Linkit, videot ja kartat

- Poistettiin 88 Livestream-linkkiesiintymää. Niissä oli 11 eri tallenneosoitetta, jotka toistuivat kahdeksassa HTML-näkymässä. Esitysten otsikot, puhujat ja tapahtumakuvaukset ovat edelleen näkyvissä.
- Korjattiin 1 145 linkkiesiintymää vaihtamalla luotettavasti tunnistettuun osoitteeseen, paikallistamalla viitteitä, päivittämällä varmennettuja HTTPS-osoitteita ja korjaamalla RSS:n liitepolut. Vanha Liitteet-linkki osoittaa raportin alkuperäiseen paikalliseen PDF-tiedostoon. CERT-FI:n ja Tampereen yliopiston Porin toiminnan osoitteet korjattiin organisaatioiden omiin sivuihin. [CERT](https://kyberturvallisuuskeskus.fi/fi/toimintamme/cert) · [Tampereen yliopisto Porissa](https://www.tuni.fi/fi/tau/tampereen-yliopisto-porissa)
- Poistettiin Livestreamin lisäksi 16 toimimatonta hyperlinkkiesiintymää, joiden teksti säilytettiin. Nykyisen kalenteritilanteen hakemiseen tarkoitetut 28 vanhaa päivä- ja kuukausilinkkiä poistettiin käytöstä. Arkistoidut kalenterisivut ja julkiset tapahtumasivut säilyvät.
- Messis-upotus ohjasi palvelun etusivulle, joten tyhjä kalenterikehys poistettiin. Webropol-upotus ohjasi kirjautumiseen, joten sen tilalla on näkyvä arkistolinkki. Avaimeton Google Maps -kartta vastasi HTTP 200. Leaflet esiintyy tutkimushistoriallisessa kuvauksessa linkkinä, ja tarkastetuista HTML-, CSS- ja JavaScript-tiedostoista ei löytynyt aktiivista Leaflet-alustusta.
- YouTube- ja Vimeo-viitteet säilytettiin. Osa videopalveluiden tarkistuspyynnöistä sai esto- tai virhevastauksen. Näiden kohteiden toisto jää manuaaliseen tarkastukseen. Molempien paikallisten MP4-tiedostojen H.264-video ja AAC-ääni luettiin ffprobella.

## Aineistot ja jäljelle jäävät tarkistukset

Kaikki 175 paikallista PDF-tiedostoa ja molemmat MP4-videot säilyvät. Ainoa muutos vanhassa uploads-hakemistossa koskee arkistoidun lomakkeen CSS:ää. Siitä korvattiin seitsemän rikkoutunutta resurssiviitettä, joissa oli täyttämätön `[SITE_ROOT]`-paikkamerkki. Suurin tiedosto on 23 818 905 tavua. Julkaisu mahtuu 1 Gt:n Pages-rajaan ja jokainen tiedosto alittaa GitHubin 100 MiB:n Git-rajan.

Tiedostojen sisältövertailussa löytyi seitsemän identtistä ryhmää. Niiden ylimääräiset kopiot vastaavat noin 135 kt:ta. Tiedostopolut säilytettiin yhteensopivuuden vuoksi. [Aineistotarkastus](asset_audit.json)

Neljä vanhoilla HTTP-osoitteilla olevaa kuvatiedostoa jäi ulkoisiksi. Elinarin MOOC-kuva, SAMKin vanhan aineiston logo ja Tampereen yliopiston elearnspace-kuva vastasivat 404. Työelämä 2020 -logo vastasi 403. Vastaavien alkuperäiskuvien sijainti on varmistettava, jotta historiallisten tunnusten tilalle voidaan palauttaa oikeat kuvat. Arkistoidun lomakkeen Open Sans -fonttipalvelu vastasi uusintatarkistuksessa 200. Tavanomaisissa sivunäkymissä käytetään paikallisia teemafontteja.

Yhteyskatkon jälkeen tarkastettiin uudelleen 312 osoitetta, joista 267 vastasi HTTP 200. CSV merkitsee 640 eri osoitteen ja viitetyypin yhdistelmää manuaaliseen tarkastukseen. Tähän kuuluvat muun muassa 404:t, joille muuttohistoriaa ei vahvistettu, palvelin- ja välityspalvelinvirheet, aikakatkaisut, kirjautumisohjaukset sekä tilanteet, joissa vanha osoite palautti vain etusivun. Nämä vastaukset eivät yksin vahvista kohteen pysyvää poistumista. [Manuaalisen tarkastuksen rivit](link_audit.csv)

## WordPressistä siivottu tekniikka

- Poistettiin 1 082 WordPress-alatunnisteen linkkiä, 3 248 metatietoa tai viittausta, 26 155 generoituun rakenteeseen kuuluvaa HTML-kommenttia sekä vanhoja kirjautumis-, kommentointi- ja kalenteritoimintoja. Historiallisissa artikkeleissa olevat WordPress-maininnat sekä hankkeiden tunnukset ja lisenssit jäävät sisältöön.
- Poistettiin 6 486 käyttämätöntä lisäosatyylien sivuviittausta, 7 647 vanhaa skriptiviittausta tai skriptilohkoa ja neljä tiedostoa, joihin ei enää ollut viitteitä. Poistetut tiedostot olivat Contact Form 7:n ja Email Before Downloadin tyylit sekä WordPressin hooks- ja i18n-kirjastojen kopiot. Korjauksessa poistettiin myös Testailua-sivun käyttämätön ja syntaktisesti viallinen materiaalikatkelma.
- Siirrettiin 69 teemaan kuuluvaa tiedostoa hakemistosta `wp-content/themes/twentythirteen/` hakemistoon `assets/twentythirteen/`. Teema ylläpitää ulkoasua ja mobiilivalikkoa. Käytössä olevat TablePress, kalenterin arkistointityylit, jQuery, Masonry ja jakopainikkeiden ikonit säilyvät staattisina resursseina. Niiden PHP- tai hallintaosia ei ole julkaistussa puussa.
- Aktiivisessa HTML-, CSS- ja RSS-viiteinventaarissa ei ole vanhaan WordPress-palveluun osoittavia HTTP-resurssiviitteitä. RSS:n alkuperäiset GUID-arvot säilytettiin tunnisteina. Historiallisissa teksteissä voi olla vanhoja osoitteita. Tulos perustuu viiteinventaarioon ja testattuihin selaintapauksiin.
- Repositorion seuratuista tiedostoista ei löytynyt WordPressin PHP-, hallinta-, tietokantadumppi- tai varmuuskopiotiedostoja. Gitleaks ei löytänyt salaisuuksia tarkastetusta Git-historiasta tai julkaistusta tiedostopuusta. Tarkastus perustuu skannerin tunnistussääntöihin ja tekstimuotoiseen aineistoon.

## Julkaisua edeltävät testit

Chromiumissa tarkistettiin 48 näkymää, 12 vanhaa URL-ohjausta ja neljä 404-tilannetta. Testit tehtiin 390 ja 1 440 pikselin leveyksillä sekä GitHubin projektipolussa että verkkotunnuksen juuressa. Otos kattoi valikon, haun, arkistot, tapahtumakalenterin, Livestream-siivouksen ja lomakearkiston. Testissä ei havaittu JavaScript-poikkeuksia tai paikallisia 404-resursseja. Ulkoisten palvelujen verkkotarkistus tehtiin selaintestistä erillään. [Selaintulokset](maintenance-browser.json)

Lisättiin 1 082 canonical-osoitetta ja 1 062 osoitetta sisältävä sivukartta. Hakutulossivu ja 404 ovat merkitty `noindex`. Sivukartta ja robots.txt osoittavat nykyiseen GitHub Pages -projektiosoitteeseen. Hakurobotit hakevat robots.txt:n verkkotunnuksen juuresta. Projektipolussa julkaistava tiedosto on käytettävissä, mutta juuren robots.txt tulee verkkotunnuksen omasta julkaisusta.

Seuraavassa vaiheessa kannattaa tarkistaa ulkoiset kuvat ja videoiden toisto selaimella, käydä läpi estovastaukset sekä arvioida yhteisen valikon ja ylätunnisteen erottamista sivuista. Uuden sisällön lisäämisen vaiheet ja manuaaliset tarkistuskomennot ovat README:ssä. [Ylläpito-ohje](../README.md#staattisen-sivuston-ylläpito)
