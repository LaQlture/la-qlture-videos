# Production quotidienne — la.qlture (TikTok)

Ce fichier est le mode d'emploi suivi chaque jour par la tâche programmée.
Objectif : fabriquer les **2 vidéos du jour** et les programmer sur TikTok via Buffer (heure de Paris) :
- **12 h 30** → `histoire` (pause déjeuner)
- **19 h 30** → `quiz` (le soir, quand on a le temps de jouer)

(Depuis le 29/11/2026 : 2 vidéos par jour. Depuis le 01/12/2026 : histoire à 12 h 30 et quiz à 19 h 30,
nouveau format décidé après l'analyse des stats du 30/11 — voir « Pourquoi ce format » en bas.)

**Numérotation** : chaque vidéo porte un numéro par type (« Quiz n°6 », « Histoire n°5 » — avec « n° », **jamais « #6 »**,
que TikTok prendrait pour un hashtag), affiché à l'écran
et au début de la légende, pour retrouver facilement les vidéos dans les analyses. Numéro = plus grand numéro
du même type dans `historique.md` + 1 (champ `"numero"` du JSON, obligatoire).

## 1. Qu'y a-t-il déjà de fait aujourd'hui ?

Traiter les deux vidéos **séparément**. Pour chacune (`quiz`, puis `histoire`) :
si `contenu/<date>_<type>.json` **et** `videos/<date>_<type>.mp4` existent déjà, vérifier dans Buffer
(`list_posts` sur la chaîne TikTok la.qlture, `dueAt` sur la journée) qu'un post est déjà programmé à son horaire
(histoire 12 h 30, quiz 19 h 30) :
si oui, ne pas la refaire. Ne faire que celle(s) qui manque(nt).

## 2. Écrire le contenu

Lire d'abord `historique.md` : **ne jamais réutiliser** un sujet d'histoire ni une question de quiz déjà listés.
Chaque fait, date, chiffre et bonne réponse doit être **vérifié par une recherche web** (sources fiables) avant d'être écrit.
En cas de doute sur un fait : le retirer ou le remplacer.

### Quiz → `contenu/<date>_quiz.json`
```json
{
 "type": "quiz", "date": "AAAA-MM-JJ", "numero": 6, "demain": "histoire",
 "questions": [
  {"level": "FACILE", "q": "Quelle planète est surnommée la planète rouge ?",
   "opts": ["Vénus", "Mars", "Jupiter"], "ans": 1, "tts_ans": "Mars !"},
  {"level": "DIFFICILE", "q": "…", "opts": ["…","…","…"], "ans": 2, "tts_ans": "…", "fact": "Anecdote courte (≤ 32 caractères)"}
 ],
 "legende": "Quiz n°6 🧠 Seuls les vrais cerveaux font 10/10 ! 0-4 débutant · 5-7 cultivé · 8-9 génie · 10 légende. Partage à un pote pour voir s'il fait mieux que toi 👇 #quiz #culturegenerale #quizz #testtesconnaissances #apprendresurtiktok"
}
```
Règles :
- exactement **10 questions** : 3 `FACILE`, 3 `MOYEN`, 2 `DIFFICILE`, 2 `EXPERT`, dans cet ordre ;
- **question 1 = une question piège** : elle a l'air facile mais beaucoup de gens se trompent (ex. capitale de
  l'Australie → Canberra et non Sydney ; nombre de pattes d'une araignée…). C'est elle qui accroche : elle est à
  l'écran dès la 1re image (pas d'écran titre) et sa réponse tombe vers 4 s. Question 1 courte (≤ 50 caractères) ;
- la légende commence **toujours** par « Quiz n°N », reprend l'accroche, le barème, l'appel au **partage**,
  et 5 hashtags maximum ;
- 3 choix, **une seule** bonne réponse indiscutable ; `ans` = 0 (A), 1 (B) ou 2 (C), à varier ;
- question ≤ 70 caractères, chaque choix ≤ 18 caractères ;
- `tts_ans` = ce que la voix dit après « Réponse X : » (écrire les symboles en lettres : « a, u » pour Au) ;
- `fact` facultatif (≤ 32 caractères), surtout pour les questions DIFFICILE/EXPERT ;
- **photo-réponse** (nouvelle mise en page validée) : pour chaque question, champ `"image": "File:…"` (Wikimedia Commons,
  cherchée et vérifiée comme pour les histoires) qui montre la RÉPONSE ; un « ? » est affiché pendant la question et la
  photo apparaît avec la bonne réponse. Elle est recadrée en bandeau 780×250 : vérifier le cadrage et, si le sujet est
  coupé, ajouter `"photo_y": 0.2` (0 = haut, 1 = bas). Préférer domaine public / CC0 (le crédit s'affiche tout seul) ;
- `tts_q` facultatif : texte lu à la place de la question (ex. « la lettre double v » pour W, « Jeux olympiques » pour JO) ;
  éviter les mots rares que la voix prononce mal (ex. « Nymphéas ») ;
- thèmes variés (géographie, sciences, histoire, art, animaux, sport, langue française…).

### Histoire → `contenu/<date>_histoire.json`
```json
{
 "type": "histoire", "date": "AAAA-MM-JJ", "numero": 5, "demain": "quiz",
 "titre": "Titre (≤ 45 caractères) affiché en haut de la vidéo à côté de « HISTOIRE N°N » : il intrigue SANS dévoiler la chute",
 "segments": [
  {"texte": "Tu savais que la statue de la Liberté n'a pas toujours été verte ?", "carte": "Pas verte ?!", "image": "File:Xxx.jpg"},
  {"texte": "D'abord, elle est française !", "carte": "Made in France"},
  {"texte": "Phrase lue par la voix et affichée en sous-titres.", "carte": "1889", "image": "File:Yyy.jpg"},
  {"texte": "Texte affiché avec « guillemets » et 6 000 km.", "tts": "Texte lu sans guillemets, six mille kilomètres.", "carte": "6 000 km"}
 ],
 "legende": "Histoire n°5 — phrase d'accroche (question, sans dévoiler la chute) + « Partage-la à quelqu'un qui ne le savait pas 👇 » + 5 hashtags max (#culturegenerale #histoire #lesavaistu …)"
}
```
Règles :
- un seul sujet, raconté comme une histoire avec une chute surprenante ; ton simple, phrases courtes ;
- **12 à 15 segments**, 1 à 2 phrases chacun, **200 à 240 mots** au total (vidéo ≈ 70-80 s) ;
- **le 1er segment est une question qui NE DÉVOILE PAS la chute** : on doit avoir envie de rester pour la réponse.
  ✅ « Tu savais que la statue de la Liberté n'a pas toujours été verte ? » (on reste pour savoir de quelle couleur elle était)
  ❌ « Tu savais que la Joconde a été volée… et que c'est ce vol qui l'a rendue célèbre ? » (tout est dit dès la 1re seconde)
  Sa `carte` pose la question (« Pas verte ?! »), elle ne donne pas la réponse ;
- **le 2e segment apporte une 2e surprise avant 5 s** (ex. « D'abord, elle est française ! ») ;
- **le titre** est affiché pendant toute la vidéo : il doit donner envie sans révéler la fin.
  ✅ « Le secret de la statue de la Liberté »  ❌ « La statue de la Liberté n'était pas verte » ;
- sous-titres : découpés automatiquement aux endroits naturels (jamais une ligne qui finit par « de », « la »,
  « pour »…). Écrire des phrases simples avec de la ponctuation (virgules) aide à bien les couper ;
- sujets à privilégier : **un truc que tout le monde connaît + un secret** (monument, objet du quotidien,
  marque célèbre, expression française, invention…) ;
- **images** : au moins **5 segments** avec une vraie photo/gravure d'archive, dont le **1er segment** obligatoirement.
  Chercher sur Wikimedia Commons avec `python3 pipeline/images.py chercher "mots-clés en anglais"`, vérifier
  chaque image retenue avec `python3 pipeline/images.py voir "File:…"` puis l'outil Read (elle doit montrer
  vraiment le sujet du segment, sans texte gênant), et mettre le titre exact dans `"image"`.
  Pas de photo d'une personne vivante, rien de choquant. Le crédit de l'image s'affiche tout seul sous la photo.
  Faire les recherches une par une (Wikimedia limite les requêtes trop rapprochées) ;
- `carte` ≤ 24 caractères (mot-clé, date, chiffre) ;
- `tts` seulement si la lecture doit différer du texte affiché : chiffres avec espaces (« six mille »),
  « 1er » → « premier », sigles, guillemets ;
- pas de personne vivante dans une situation négative, pas de sujet politique clivant, pas de drame récent.

## 3. Fabriquer la vidéo
```bash
bash pipeline/setup.sh                      # installe les outils + la voix (≈ 5-10 min la 1re fois)
python3 pipeline/make.py contenu/<date>_<type>.json
```
- **Voix** : voix d'homme Chatterbox « grave » (`pipeline/voix.txt` = `chatterbox:grave`, choisie par l'utilisateur) —
  ne JAMAIS revenir à la voix Kokoro. Chaque phrase est relue automatiquement (Whisper) et refaite si elle est mal dite ;
  une ligne `ATTENTION VOIX` dans la sortie = phrase à reformuler puis relancer. Si `setup.sh` échoue sur
  « 429 Too Many Requests » (Hugging Face), attendre 1 min et relancer. La fabrication prend ≈ 15-20 min par vidéo.
- **Pas de bruitage « swoosh »** entre les images ni entre les questions (retiré à la demande de l'utilisateur) :
  ne pas le remettre.
- `LÉGENDE : …` → corriger la légende : elle doit commencer par « Quiz n°N » / « Histoire n°N » et avoir **5 hashtags maximum** (limite TikTok).
- `TROP COURT` → ajouter du contenu (segments ou détails) et relancer. Minimum 62 s (monétisation TikTok).
- Ouvrir l'image de contrôle indiquée (`verif.jpg`) avec l'outil Read et vérifier : texte lisible, rien ne déborde
  des cartes, pas de faute, numéro « n°N » correct, photos bien affichées (histoire). Corriger le JSON et relancer si besoin.
- Histoire : la ligne `images : X / Y téléchargées` doit montrer au moins 5 images ; sinon remplacer les images
  en échec (une image en échec est remplacée par une carte texte, la vidéo reste valable).

## 4. Mettre en ligne la vidéo
```bash
git add contenu videos historique.md
git commit -m "Vidéo du <date> : <type> — <sujet>"
git -c push.negotiate=true push origin main
```
Ajouter d'abord dans `historique.md` la ligne du jour (date, type, sujet ou liste courte des 10 réponses).
Vérifier que `https://raw.githubusercontent.com/LaQlture/la-qlture-videos/main/videos/<date>_<type>.mp4`
répond 200 (`curl -sIL`).

## 5. Programmer sur Buffer
- `get_account` → organisation « My organization » + heure actuelle (pour le décalage horaire : +01:00 l'hiver, +02:00 l'été).
- `list_channels` → chaîne TikTok **la.qlture**.
- `create_post` (un post par vidéo) : `channelId` TikTok, `mode: customScheduled`,
  `dueAt: <date>T12:30:00+01:00` pour l'histoire, `<date>T19:30:00+01:00` pour le quiz (+02:00 l'été),
  `schedulingType: automatic`, `text` = `legende`, `assets: [{video: {url: <lien raw>}}]`,
  `metadata: {tiktok: {isAiGenerated: true}}` (case « contenu généré par IA » **cochée** depuis le 27/11 :
  la voix est une IA, et les vidéos publiées avec la case décochée faisaient 0 vue).
- Si une chaîne **YouTube** est connectée : même vidéo en `metadata.youtube` `{type: "short", title: <titre ≤ 90 car. + #shorts>,
  categoryId: "27", madeForKids: false}`.
- Si l'horaire d'une vidéo est déjà passé : la programmer le lendemain à la même heure et le signaler
  (en vérifiant qu'aucune vidéo du même type n'est déjà prévue à ce créneau).
- Limite du forfait Buffer : 10 posts programmés en même temps (largement suffisant pour 2 par jour).

## 6. En cas de problème
Ne jamais programmer une vidéo défectueuse ou un contenu non vérifié. Si une étape échoue après une nouvelle tentative,
s'arrêter et envoyer un message clair à l'utilisateur (ce qui a échoué, ce qui reste à faire).
Terminer par un court résumé, pour chacune des 2 vidéos : numéro (Quiz n°N / Histoire n°N), sujet, durée, heure de publication.

## Pourquoi ce format (analyse des stats du 30/11/2026)
- Les vidéos plafonnent à ~500 vues puis meurent en 24 h : TikTok ne les pousse pas plus loin car on les quitte trop vite.
- Ancien quiz : 4,5 s d'écran titre + 1re réponse à 11 s → 8 s regardées en moyenne, la plupart partaient avant la
  1re réponse. Nouveau quiz : question 1 (piège) à l'écran dès la 1re image avec « Seuls les vrais cerveaux font 10/10 »,
  1re réponse vers 4 s, compte à rebours 2 s (facile/moyen) ou 3 s (difficile/expert), ≈ 70-80 s au total,
  fin = barème + « Partage ce quiz à un pote » (le partage est l'un des signaux les plus forts pour TikTok).
- Histoire statue de la Liberté (accroche-question) : 12,4 s regardées ; Joconde (accroche qui dévoile tout) : 5,8 s.
  D'où : accroche-question, 2e surprise avant 5 s, titre qui intrigue sans dévoiler, vraies images.
