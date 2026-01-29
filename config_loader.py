# -*- coding: utf-8 -*-
"""
Gestionnaire centralisé de configuration
Charge les paramètres de base de données depuis config.json
"""

import json
import os
from pathlib import Path

class ConfigLoader:
    """Classe pour charger et gérer la configuration centralisée"""
    
    _instance = None
    _config = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConfigLoader, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._config is None:
            self.load_config()
    
    def load_config(self):
        """Charge la configuration depuis config.json"""
        config_path = Path(__file__).parent / 'config.json'
        
        if not config_path.exists():
            raise FileNotFoundError(f"config.json non trouvé: {config_path}")
        
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                self._config = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"Erreur de parsing config.json: {e}")
    
    def get_db_config(self):
        """Retourne la configuration complète de la base de données"""
        if self._config is None:
            self.load_config()
        
        return self._config.get('database', {})
    
    def get_db_host(self):
        """Retourne l'IP/host du serveur de base de données"""
        db_config = self.get_db_config()
        return db_config.get('host', 'localhost')
    
    def get_db_user(self):
        """Retourne le nom d'utilisateur PostgreSQL"""
        db_config = self.get_db_config()
        return db_config.get('user', 'postgres')
    
    def get_db_password(self):
        """Retourne le mot de passe PostgreSQL"""
        db_config = self.get_db_config()
        return db_config.get('password', 'root')
    
    def get_db_name(self):
        """Retourne le nom de la base de données"""
        db_config = self.get_db_config()
        return db_config.get('database', 'efla_db')
    
    def get_db_port(self):
        """Retourne le port PostgreSQL"""
        db_config = self.get_db_config()
        return db_config.get('port', 5432)
    
    def get_connection_params(self):
        """Retourne tous les paramètres de connexion sous forme de dictionnaire"""
        return {
            'host': self.get_db_host(),
            'user': self.get_db_user(),
            'password': self.get_db_password(),
            'database': self.get_db_name(),
            'port': self.get_db_port()
        }


# Fonction de commodité pour un accès direct
def get_db_connection_params():
    """Retourne les paramètres de connexion à la base de données"""
    loader = ConfigLoader()
    return loader.get_connection_params()

def get_db_host():
    """Retourne l'IP du serveur"""
    loader = ConfigLoader()
    return loader.get_db_host()
