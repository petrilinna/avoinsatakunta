# Avoin Satakunta

Staattinen kopio osoitteesta [www.avoinsatakunta.fi](https://www.avoinsatakunta.fi/). Julkaistava puu on `site/`. Inventaario ja testitulokset ovat `reports/`-hakemistossa. Alkuperäisen teeman, kirjoitusten ja navigaation HTML tulee WordPressin julkisista vastauksista.

## Paikallinen käyttö

Tarvitset Python 3.11:n tai uudemman.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/check_site.py site
python -m http.server 8000 --directory site
```

Avaa selaimessa `http://localhost:8000/`. Projektipolun testaamiseksi tarjoile sama hakemisto palvelimen `/avoinsatakunta/`-polussa.

## Inventaario ja uudelleenrakennus

```sh
python scripts/mirror.py --inventory-only
python scripts/mirror.py
python scripts/check_site.py site
```

Työkalu lukee robots.txt:n, XML-sivukartat ja REST-kokoelmat ja seuraa julkisilla sivuilla olevia linkkejä, tyylitiedostoja ja resurssiviitteitä. Oletuksena pyyntöjen aloitusten välissä on vähintään 0,5 sekuntia. Kerralla on käynnissä enintään viisi pyyntöä, ja näiden yhteinen latausraja on 2 MiB/s. Asetuksia voi muuttaa valitsimilla `--delay`, `--workers` ja `--max-bytes-per-second`. Välimuisti on `.cache/wordpress/`. Keskeytyksen jälkeen aja sama komento. Valmiit vastaukset säilyvät ja keskeneräiset tiedostot haetaan uudelleen. Uutta tilannekuvaa varten valitse uusi `--cache`-hakemisto. Voit lisätä tunnetun julkisen osoitteen antamalla `--seed URL`.

Anna cPanelista kopioidun uploads-puun juuri esimerkiksi muodossa `--uploads /polku/wp-content/uploads`. Juuren alla ovat vuosihakemistot `2015/`, `2016/` jne. Työkalu käyttää paikallista tiedostoa vain, kun sen polku tulee julkisessa sivustossa olevasta viitteestä. Käytä uutta välimuistia, jos haluat lähdetiedostojen vaihtuvan verkosta paikallisiin. Pidä cPanelin arkistot ja muut varmuuskopiot työpuun ulkopuolella.

Staattinen haku indeksoi sivujen, kirjoitusten ja RESTissä listattujen tapahtumien tekstin. Linkit ovat suhteellisia. WordPressin vanhat osoitteet kuten `/?p=123` ja `/page/2/?cat=-1` reititetään JavaScriptillä, kun vastine löytyy. Puhtaiden URL-polkujen hakemistot palvelevat tiedostoa `index.html`. Ulkoiset upotukset tarvitsevat yhteyden omaan palveluunsa. Kaikkia WordPressin palvelintoimintoja ei voi käyttää staattisella sivustolla. Tarkempi erittely on kartoitusraportissa.

## Koko ja tutkimusaineistot

`reports/mirror.json` sisältää suurimmat tiedostot, täysin identtisten kuvien ryhmät sekä RESTin mediatietueet, joille ei löytynyt julkista viitettä. WordPressin eri kuvakoot voivat olla käytössä responsiivisissa `srcset`-viitteissä. Alkuperäisten julkaisujen, tutkimusaineistojen ja niiden osoitteiden säilyttämiseksi kopiot jätetään oletuksena paikoilleen.

Julkaistava puu pysäytetään 1 000 000 000 tavun kohdalla. GitHub varoittaa yli 50 MiB:n Git-tiedostoista ja estää yli 100 MiB:n tiedostot. Tarvittaessa julkaise erikseen hyväksytty julkinen aineisto GitHub Releasesissa. Käytä pysyvää versiotunnistetta ja tarkista SHA-256-tiiviste ennen ja jälkeen siirron. Anna `--release-map releases.json`, jossa avain on alkuperäinen julkinen URL ja arvo tiedoston HTTPS-latausosoite. Sivujen viitteet ohjataan julkaisuun. GitHub Pages ei tarjoa palvelinpuolen uudelleenohjausta vanhasta suorasta tiedosto-osoitteesta. Säilytä aineiston vanha URL, kun se mahtuu Pagesiin. [GitHub Pagesin rajat](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) · [Suurten tiedostojen GitHub-ohje](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)

## GitHub Pages

1. Tarkista kehityshaaran muutos ja yhdistä hyväksytty PR kohderepositorion oletushaaraan.
2. Valitse repositoriossa **Settings → Pages → Build and deployment → Source → GitHub Actions**. Yksityinen lähderepo vaatii Pagesia tukevan GitHub-tilauksen. Julkaisun näkyvyys määräytyy GitHub Pagesin asetuksista.
3. Avaa **Actions → Tarkista ja julkaise GitHub Pages → Run workflow**, valitse oletushaara ja ota käyttöön `publish`. PR:n ja pushin yhteydessä Actions tekee tarkistuksen. Julkaisu ajetaan erikseen.
4. Projektiosoite on `https://petrilinna.github.io/avoinsatakunta/`. Verkkotunnuksen siirrossa määritä oma verkkotunnus Pages-asetuksissa ja koordinoi DNS-muutos erikseen. [Oman verkkotunnuksen GitHub-ohje](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/about-custom-domains-and-github-pages)

## Staattisen sivuston ylläpito

Tavallisessa ylläpidossa muokataan tiedostoja hakemistossa `site/`. Uusi sivu tai hankesivu lisätään omaan hakemistoonsa muodossa `site/uusi-hanke/index.html`. Käytä mallina lähintä olemassa olevaa hankesivua. Säilytä suhteelliset linkit ja tarkista otsikko sekä metakuvaus. Valikko on tällä hetkellä kopioituna sivujen HTML:ään. Valikkotason muutos tehdään sivuille yhtenäisesti. Lisää hakutulos tarvittaessa tiedostoon `site/_haku/index.json` käyttämällä muiden tietueiden kenttiä ja hakusivulta suhteellista osoitetta.

Teeman CSS, JavaScript, fontit ja kuvat ovat hakemistossa `site/assets/twentythirteen/`. Tutkimusjulkaisujen ja aineistojen vanhat `wp-content/uploads/`-osoitteet toimivat edelleen. Käytä olemassa olevia osoitteita, kun viittaat vanhaan aineistoon.

Jos peili rakennetaan uudelleen julkisesta WordPressistä, aja sen jälkeen ylläpitokorjaukset. Sama komento lisää canonical-osoitteet ja luo sivukartan uudestaan. Valitse `--base` julkaisupaikan mukaan. Käytä omaa verkkotunnusta vasta, kun se on otettu käyttöön Pagesissa. Projektisivuston mukana julkaistava robots.txt on projektipolussa. Hakurobotit lukevat robots.txt-tiedoston verkkotunnuksen juuresta.

```sh
python tools/maintain_site.py --base https://petrilinna.github.io/avoinsatakunta/
python scripts/check_site.py site --report /tmp/avoin-satakunta-local.json
python tools/check_assets.py
python tools/check_links.py --external
```

Linkkitarkistus tekee verkkopyyntöjä vain valinnalla `--external`. Tulos välimuistitetaan, ja samalle palvelimelle tehdään pyyntöjä yksitellen. Uutta verkkotarkistusta varten käytä valintaa `--cache-days 0`. Raportin `manual_review=yes` tarkoittaa, että kohde vaatii selaintarkistuksen tai uuden osoitteen etsimisen. Tarkastus ei muuta linkkejä. Tarkistetut linkkipäätökset ovat tiedostossa `tools/link_decisions.json`. [Tekninen tarkastus](reports/link_audit.md)
