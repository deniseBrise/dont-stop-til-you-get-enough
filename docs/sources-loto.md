# Sources des règles du Loto

Ce document dit d'où viennent les prix et les gains fixes du fichier `games/loto.py`,
et depuis quand ils s'appliquent. Textes consultés le 1er janvier 2027.

## Conclusion

Aucun prix ni aucun gain fixe n'a changé entre le 6 novembre 2019 et aujourd'hui. Une
seule période de règles suffit donc, jusqu'au 3 octobre 2027. Les gains du tirage
principal, du 2nd tirage et des codes ne sont pas des règles fixes : ils viennent de
l'historique de la FDJ.

| Élément | Valeur | 2019 | 2021-2022 | 2024 | 2025 | 2026 |
|---------|--------|:----:|:---------:|:----:|:----:|:----:|
| Grille simple | 2,20 € | A | – | B | C | D |
| 2nd tirage, par combinaison de 5 numéros | 0,80 € | A | – | B | C | D |
| Joker+ / Numéro7, par jeu | 1 € ou 2 €, doublé par « +ou–1 » | supposé | E, F | – | G, H | I |
| Table des gains de Joker+ / Numéro7 | voir plus bas | supposé | F | – | G, H | I |

Un tiret veut dire qu'aucun texte de cette période n'a été consulté.

## Textes

| Repère | Texte |
|--------|-------|
| A | [Dossier « Nouveau Loto 2019 »](https://tirage-gagnant.com/43153/nouveau-loto-2019-dossier/), site indépendant de la FDJ : « Prix de la grille Loto classique : 2,20€, rien ne change », « Le prix de cette option est fixé à 0,80€ » |
| B | [Loto, décision ANJ 2024-PR-109](https://anj.fr/sites/default/files/2024-07/D%C3%A9cision%202024-PR-109_Homologation_R%C3%A8glement_Loto_Ligne_PDV-2.pdf), article 5 |
| C | [Loto, décision ANJ 2025-PR-227](https://www.anj.fr/sites/default/files/2025-12/D%C3%A9cision%202025-PR-227_0.pdf), article 5 |
| D | [Loto, décision ANJ 2026-PR-023](https://www.anj.fr/sites/default/files/2026-02/D%C3%A9cision%20n%C2%B0%202026-PR-023_HOM%20R%C3%A8glement_Loto2dTirage_PDV-Ligne.pdf), articles 3, 5, 7 et 8 |
| E | [Joker+, décision ANJ 2021-221](https://www.anj.fr/sites/default/files/2021-10/D%C3%A9cision%202021-221_Info_Pr%C3%A9alable_Joker%2B_R%C3%A9seau_Physique_Ligne_LFDJ.pdf) : poursuite d'un jeu « jusqu'à présent exploité », mise de 1 à 8 €, 59,87 % des mises rendues |
| F | Joker+, décisions ANJ [2022-PR-113](https://anj.fr/sites/default/files/2022-06/D%C3%A9cision%202022-PR-113%20Homologation_R%C3%A8glement_Particulier_Joker%2B_%20PDV-Ligne-2.pdf) et [2022-PR-119](https://anj.fr/sites/default/files/2022-06/D%C3%A9cision%202022-PR-119%20Homologation_R%C3%A8glement_Particulier_Joker%2B_%20PDV-Ligne-3.pdf), article 8 |
| G | [Joker+, décision ANJ 2025-PR-052](https://anj.fr/sites/default/files/2025-03/D%C3%A9cision%202025-PR-052_Homologation_R%C3%A8glement_Joker%2B-Ligne_PDV-2.pdf), article 8 |
| H | [Joker+, décision ANJ 2025-PR-175](https://anj.fr/sites/default/files/2025-09/D%C3%A9cision%20n%C2%B0%202025-PR-175%20du%2023%20septembre%202025.pdf), article 8 |
| I | [Numéro7, décision ANJ 2026-PR-021](https://www.anj.fr/sites/default/files/2026-02/D%C3%A9cision%20n%C2%B0%202026-PR-021_HOM%20R%C3%A8glement_Num%C3%A9ro7_PDV-Ligne.pdf), articles 5 et 8 |

## Ce qui a été vérifié

- **Numéro7.** Les couples « gain, une chance sur » des cinq éditions F à I ont été
  extraits et comparés par un script : ils sont identiques.
- **Grilles multiples et limites.** L'édition D autorise les mêmes grilles que la spec, 6
  grilles par bulletin et 4 000 € par prise de jeu.
- **Calendrier.** Le fichier officiel compte un tirage chaque lundi, mercredi et samedi,
  sans aucune date manquante, du 6 novembre 2019 au 30 décembre 2026. Le premier tirage
  de la formule, le 4 novembre 2019, ne figure dans aucun fichier de la FDJ.

## Ce qui reste supposé

- **Joker+ de novembre 2019 à octobre 2021.** Aucun règlement de cette période n'a été
  retrouvé. La décision E parle de la poursuite du même jeu : ses prix et ses gains sont
  donc supposés identiques à ceux de 2022.
- **Prix du Loto en 2019.** La source A n'est pas un texte officiel, mais ses deux prix
  sont ceux de tous les règlements suivants.
