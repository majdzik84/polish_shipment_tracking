# Fork majdzik84 — poprawki ORLEN Paczki

Baza: `radzio/polish_shipment_tracking`, commit
`e7e1f33` (wersja 1.11.5). Zachowano historię Git autora i jego poprawkę DHL
`TT_OWL` → `waiting_for_pickup`.

Nasze zmiany funkcjonalne są osobnym commitem względem upstreamu. Dzięki temu
można scalać kolejne wersje autora, zachowując własne zmiany i rozwiązując
ewentualne konflikty w konkretnych fragmentach.

## Nasze poprawki

- Nieaktualny status z listy konta ORLEN jest uzupełniany nowszym, rozpoznanym
  zdarzeniem z publicznego śledzenia, po sprawdzeniu numeru i daty.
- Publiczny kod `680` → `handed_out_for_delivery` („W doręczeniu”).
- `intransit` z dokładnym opisem „Paczka w drodze do punktu odbioru” lub
  „Twoja paczka jest już w drodze do punktu odbioru” → „W doręczeniu” także
  bez publicznego śledzenia. Ogólny `intransit` i sortownie → „W drodze”.
- Oczekiwanie na odbiór (publiczny wpis `690`) → `waiting_for_pickup`.
- „Odebrana przez kuriera” → transport, bez mylenia z odbiorem przez adresata.
- Przy awarii publicznego śledzenia pozostają dane konta. Publiczny endpoint
  otrzymuje tylko numer paczki i nazwę callbacku, bez telefonu, PIN-u i tokenu.
- Zachowano oryginalną odpowiedź konta w `raw_response`; `status_raw` może
  zawierać nowszy polski opis lub techniczny kod `ORLEN_WEB_680`.
- GLS korzysta z dedykowanych dla integracji endpointów `/api/v1/ha/...`
  zamiast ścieżek `mygls-*`, które GLS zastrzegł dla aplikacji mobilnej.

Kod funkcjonalny forka obejmuje `api_orlen.py`, `helpers.py` i `api_gls.py`.
Wersja manifestu forka: `1.11.5.4`. Pozostałe zmiany to testy, CI i dokumentacja.
Przywrócono plik GPL-3.0 `LICENSE` z repozytorium źródłowego stirante, zgodnie
z licencją wskazaną w README autora. Usunięto z manifestu zależności dostarczane
przez HA. Pliki tekstowe mają zakończenia LF, aby Windows nie utrudniał merge'ów.
Nie dołączono danych kont, PIN-ów, prywatnych odpowiedzi API ani tymczasowej
diagnostyki konkretnej przesyłki. Testy wykorzystują sztuczne identyfikatory.

## Instalacja

W HACS dodaj repozytorium `majdzik84/polish_shipment_tracking` jako integrację
niestandardową i korzystaj z jego gałęzi `main`, albo pobierz archiwum kodu.
Zastąp istniejący katalog `/config/custom_components/polish_shipment_tracking/`
katalogiem integracji z forka po wykonaniu kopii zapasowej, a następnie zrestartuj HA.
To ten sam identyfikator integracji: nie instaluj jednocześnie dwóch kopii
radzio i majdzik84. Własna karta dashboardu nie wymaga zmian.

## Aktualizacje z repozytorium radzio

Aktualizujemy przez **merge**, zachowując historię i nasze commity.
Nie zastępuj gałęzi `main` kodem autora przez `reset --hard`, wymuszone wypchnięcie
ani opcję GitHuba „Discard commits”. To usunęłoby poprawki z bieżącej gałęzi.

Najprostsza obsługa: poproś o aktualizację tego forka z repozytorium radzio
z zachowaniem poprawek ORLEN. Przed publikacją należy przejrzeć różnice i uruchomić testy.

W lokalnym klonie są dwa zdalne repozytoria:

```text
origin    https://github.com/majdzik84/polish_shipment_tracking.git
upstream  https://github.com/radzio/polish_shipment_tracking.git
```

W nowym klonie najpierw dodaj `upstream`:

```sh
git remote add upstream https://github.com/radzio/polish_shipment_tracking.git
```

Gdy katalog roboczy jest czysty, przygotuj aktualizację na nowej gałęzi
(przy kolejnej aktualizacji wybierz nową nazwę gałęzi):

```sh
git fetch origin
git fetch upstream
git switch -c codex/sync-upstream-1 origin/main
git merge --no-ff upstream/main
python -m pip install aiohttp async-timeout tzdata
python -m unittest discover -s tests -p 'test_*.py' -v
git diff origin/main
git push -u origin codex/sync-upstream-1
```

Jeżeli wystąpią konflikty, zatrzymaj aktualizację i rozwiąż je, zachowując
reguły opisane powyżej. Git nie nadpisze ich po cichu. Aby przerwać trwający
merge, użyj `git merge --abort`. Po scaleniu nowszej wersji autora zaktualizuj
wersję manifestu forka, zachowując jego adresy i właściciela, i zapisz zmiany commitem.

Na GitHubie otwórz pull request **wewnątrz forka majdzik84**, z gałęzi
aktualizacyjnej do `main`, sprawdź różnice i wyniki testów, a następnie scal PR.
Nie używaj domyślnego PR do repozytorium autora, jeśli celem jest aktualizacja forka.

## Testy i ograniczenia

17 testów ORLEN obejmuje mapowanie transportu/doręczenia/odbioru, dokładny
opis z API konta, niedostępność publicznego źródła, kolejność i daty zdarzeń,
nieznane statusy, filtrowanie paczek wychodzących i ochronę statusów końcowych.
Workflow `Shipment regression tests` uruchamia również testy odziedziczone po autorze
przy pushu do `main` i przy pull requestach. Testy zmniejszają ryzyko regresji;
nie zastępują przeglądu zmian i sprawdzenia integracji w HA.

Publiczny endpoint jest nieudokumentowany; daty bez strefy interpretujemy jako
czas Europe/Warsaw na podstawie zaobserwowanych danych. Przy niedostępności
źródła integracja korzysta z API konta, którego status może być opóźniony.
Nie wykonujemy automatycznej synchronizacji ani automatycznego wdrożenia do HA.
