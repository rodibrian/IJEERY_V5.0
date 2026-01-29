-- ========================================
-- SCRIPT DE CORRECTION DES SÉQUENCES
-- Exécutez ceci dans pgAdmin ou psql après import manuel
-- ========================================

-- Catégories Articles
SELECT setval('tb_categoriearticle_idca_seq', (SELECT MAX(idca) FROM tb_categoriearticle) + 1);

-- Catégories Comptes
SELECT setval('tb_categoriecompte_idcc_seq', (SELECT MAX(idcc) FROM tb_categoriecompte) + 1);

-- Clients
SELECT setval('tb_client_idclient_seq', (SELECT MAX(idclient) FROM tb_client) + 1);

-- Fournisseurs
SELECT setval('tb_fournisseur_idfrs_seq', (SELECT MAX(idfrs) FROM tb_fournisseur) + 1);

-- Articles
SELECT setval('tb_article_idarticle_seq', (SELECT MAX(idarticle) FROM tb_article) + 1);

-- Personnel
SELECT setval('tb_personnel_idpersonnel_seq', (SELECT MAX(idpersonnel) FROM tb_personnel) + 1);

-- Fonctions
SELECT setval('tb_fonction_idfonction_seq', (SELECT MAX(idfonction) FROM tb_fonction) + 1);

-- Type Client
SELECT setval('tb_typeclient_idtypeclient_seq', (SELECT MAX(idtypeclient) FROM tb_typeclient) + 1);

-- Type Paiement
SELECT setval('tb_typepmt_idtypepmt_seq', (SELECT MAX(idtypepmt) FROM tb_typepmt) + 1);

-- Unités
SELECT setval('tb_unite_idunite_seq', (SELECT MAX(idunite) FROM tb_unite) + 1);

-- Magasins
SELECT setval('tb_magasin_idmagasin_seq', (SELECT MAX(idmagasin) FROM tb_magasin) + 1);

-- Banques
SELECT setval('tb_banque_idbanque_seq', (SELECT MAX(idbanque) FROM tb_banque) + 1);

-- Caisses
SELECT setval('tb_caisse_idcaisse_seq', (SELECT MAX(idcaisse) FROM tb_caisse) + 1);
