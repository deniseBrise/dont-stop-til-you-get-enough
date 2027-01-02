# Spec Delta

## Purpose

Donne à l'utilisateur une appli locale simple à lancer, claire en cas de problème, et respectueuse de ses données.

## ADDED Requirements

### Requirement: Lancement local
Le système SHALL se lancer avec une seule commande, ouvrir l'interface dans le navigateur et n'être accessible que depuis la machine de l'utilisateur.

#### Scenario: Démarrage
- **WHEN** l'utilisateur lance la commande de l'appli
- **THEN** l'interface s'ouvre dans le navigateur en moins de 10 secondes, même si une nouvelle version doit d'abord convertir les données : elle affiche alors l'avancement
- **AND** elle n'est pas joignable depuis une autre machine du réseau

#### Scenario: Adresse stable
- **WHEN** l'utilisateur lance la commande sans choisir de port
- **THEN** l'appli s'ouvre toujours à la même adresse, sur le port 7777

#### Scenario: Port déjà pris
- **WHEN** un autre programme utilise déjà le port par défaut, ou celui que l'utilisateur a choisi
- **THEN** l'appli ne démarre pas, et un message donne le numéro de ce port et la façon d'en choisir un autre
- **AND** elle ne change pas de port d'elle-même

#### Scenario: Page d'un autre site
- **WHEN** une page d'un autre site, ouverte sur la même machine, tente de joindre l'appli ou de l'afficher dans un cadre, même par un nom de domaine qui désigne cette machine
- **THEN** la requête est refusée ou reste sans effet : rien n'est lu, calculé, téléchargé ni enregistré, et l'appli ne s'affiche pas dans ce cadre

#### Scenario: Appli déjà lancée
- **WHEN** la commande est lancée une seconde fois, même pendant que l'appli démarre encore
- **THEN** l'interface existante s'ouvre et aucun second moteur de calcul ne démarre
- **AND** si cette commande demande un autre nombre de cœurs, ou si des fichiers de l'appli ou d'un modèle ont changé depuis le démarrage, l'appli indique qu'il faut d'abord la fermer

#### Scenario: Fermeture de l'appli
- **WHEN** l'utilisateur choisit « Quitter »
- **THEN** le calcul en cours se met en pause et l'appli s'arrête
- **AND** fermer seulement l'onglet du navigateur ne l'arrête pas : ses calculs continuent

### Requirement: Navigation
L'interface SHALL donner accès aux écrans Tester, Comparer, Prédire et Aide depuis chaque page, avec l'état du calcul en cours.

#### Scenario: Calcul en cours
- **WHEN** un test est en cours
- **THEN** chaque page affiche son avancement et un accès à son suivi

### Requirement: Volet des jeux
Les écrans Tester, Comparer et Prédire SHALL montrer à gauche la liste des jeux, chacun avec son logo et son nombre de tirages, dans l'ordre que déclarent leurs fichiers. Le jeu choisi SHALL valoir pour ces trois écrans, et rester choisi à la prochaine ouverture.

#### Scenario: Changement de jeu
- **WHEN** l'utilisateur choisit un autre jeu dans l'écran Comparer, puis ouvre Tester et Prédire
- **THEN** les trois écrans portent sur ce jeu : ses résultats, ses options et ses prochains tirages
- **AND** ce choix ne lance aucun calcul ni téléchargement

#### Scenario: Jeu sans historique
- **WHEN** un jeu n'a pas encore d'historique
- **THEN** le volet l'indique à la place du nombre de tirages

#### Scenario: Logo manquant
- **WHEN** le logo d'un jeu n'a pas encore été récupéré, ou n'existe pas
- **THEN** le nom du jeu s'affiche à la place

#### Scenario: Jeu retiré
- **WHEN** le fichier d'un jeu déjà testé a été retiré, ou ne se charge plus
- **THEN** le jeu reste dans le volet, avec une mention qui le dit, et ses résultats restent consultables

#### Scenario: Petit écran
- **WHEN** la page fait 390 pixels de large
- **THEN** la liste des jeux passe au-dessus de l'écran, et la page ne défile pas de gauche à droite

### Requirement: Aide et vocabulaire
L'interface SHALL proposer une aide qui définit en langage simple chaque terme de l'appli : vocabulaire du cadrage, indicateurs, note et mentions du classement, avec une recherche.

#### Scenario: Terme inconnu
- **WHEN** l'utilisateur active un terme du vocabulaire dans un écran
- **THEN** sa définition s'affiche sans quitter l'écran, avec un lien vers l'aide complète

#### Scenario: Recherche
- **WHEN** l'utilisateur cherche « battu » dans l'aide
- **THEN** la définition apparaît, quels que soient les majuscules et les accents saisis

#### Scenario: Vocabulaire complet
- **WHEN** un terme du vocabulaire du cadrage n'a pas de définition dans l'aide
- **THEN** un contrôle automatique le signale

### Requirement: Écrans vides utiles
Un écran sans donnée SHALL expliquer quoi faire ensuite, avec un accès direct à cette action.

#### Scenario: Aucun test
- **WHEN** l'utilisateur ouvre Comparer sans avoir lancé de test
- **THEN** l'écran l'explique et mène à l'écran Tester

### Requirement: Messages compréhensibles
En cas d'erreur, l'interface SHALL dire en français ce qui s'est passé et quoi faire. Elle MUST NOT afficher de détail technique brut, qui est écrit dans un journal local.

#### Scenario: Erreur imprévue
- **WHEN** une erreur non prévue survient
- **THEN** l'utilisateur lit une phrase claire et l'emplacement du journal
- **AND** l'appli reste utilisable

### Requirement: Données locales
Le système SHALL conserver l'historique, les tests et les prédictions dans un seul dossier local, dont l'aide indique l'emplacement. Le bas de chaque page SHALL afficher discrètement la taille de ces données et l'espace libre du disque, et rien d'autre. Il MUST NOT envoyer de données d'usage.

#### Scenario: Place sur le disque
- **WHEN** les données occupent 1,2 Go et que le disque a 35 Go libres
- **THEN** le bas de chaque page affiche « Données : 1,2 Go sur 35 Go libres »
- **AND** dès que la taille des données atteint l'espace libre, ce texte passe en rouge et ajoute « disque bientôt plein »

#### Scenario: Échanges réseau
- **WHEN** l'appli est utilisée, mises à jour comprises
- **THEN** ses seules requêtes vers l'extérieur vont au site de la FDJ, à la demande de l'utilisateur

#### Scenario: Coupure pendant une écriture
- **WHEN** la machine s'éteint pendant un enregistrement
- **THEN** les données déjà enregistrées restent lisibles au redémarrage

### Requirement: Utilisation au clavier et lisibilité
L'interface SHALL être utilisable au clavier, avec un contraste de texte d'au moins 4,5 pour 1, et ne jamais transmettre une information par la seule couleur.

#### Scenario: Lancer un test au clavier
- **WHEN** l'utilisateur n'emploie que le clavier
- **THEN** il peut cocher des réglages, lancer un test et lire son résultat

### Requirement: Jeu responsable
L'interface SHALL afficher la perte moyenne à côté de tout retour inférieur à 1 € par euro joué, et donner dans l'aide un accès à Joueurs Info Service.

#### Scenario: Aide
- **WHEN** l'utilisateur ouvre l'aide
- **THEN** il y trouve l'adresse joueurs-info-service.fr et le numéro 09 74 75 13 13
