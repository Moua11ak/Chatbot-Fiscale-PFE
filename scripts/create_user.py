#!/usr/bin/env python
"""
CLI — Créer / lister / désactiver des comptes admin sans passer par l'interface.

Exemples :
    python scripts/create_user.py --email alice@finances.gov.tn --name "Alice Ben Ali" --role super_admin
    python scripts/create_user.py --email bob@impots.gov.tn --name "Bob Trabelsi"
    python scripts/create_user.py --list
    python scripts/create_user.py --disable alice@finances.gov.tn
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.embedder import init_db
from storage.users import init_users_table, create_user, list_users, update_user_status, get_user_by_email
from api.auth import hash_password


def cmd_create(args: argparse.Namespace) -> None:
    password = getpass.getpass("Mot de passe : ")
    confirm  = getpass.getpass("Confirmer     : ")
    if password != confirm:
        print("❌  Les mots de passe ne correspondent pas.")
        sys.exit(1)
    if len(password) < 8:
        print("❌  Le mot de passe doit faire au moins 8 caractères.")
        sys.exit(1)
    try:
        user = create_user(
            email=args.email,
            name=args.name,
            password_hash=hash_password(password),
            role=args.role,
            status="active",
        )
        print(f"✅  Compte créé : {user['email']}  rôle={user['role']}  statut=actif")
    except Exception as exc:
        print(f"❌  Erreur : {exc}")
        sys.exit(1)


def cmd_list() -> None:
    users = list_users()
    if not users:
        print("Aucun utilisateur enregistré.")
        return
    print(f"\n{'ID':>4}  {'Email':<36}  {'Nom':<25}  {'Rôle':<12}  Statut")
    print("─" * 92)
    for u in users:
        print(f"{u['id']:>4}  {u['email']:<36}  {u['name']:<25}  {u['role']:<12}  {u['status']}")
    print()


def cmd_disable(email: str) -> None:
    user = get_user_by_email(email)
    if not user:
        print(f"❌  Utilisateur introuvable : {email}")
        sys.exit(1)
    update_user_status(user["id"], "disabled")
    print(f"✅  Compte désactivé : {email}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Gestion des comptes admin RAG DGI")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--email",   metavar="EMAIL", help="Créer un compte pour cet email")
    group.add_argument("--list",    action="store_true", help="Lister tous les comptes")
    group.add_argument("--disable", metavar="EMAIL", help="Désactiver un compte")

    parser.add_argument("--name", default="", help="Nom complet (requis avec --email)")
    parser.add_argument("--role", default="admin", choices=["admin", "super_admin"], help="Rôle (défaut : admin)")
    args = parser.parse_args()

    init_db()
    init_users_table()

    if args.list:
        cmd_list()
    elif args.disable:
        cmd_disable(args.disable)
    else:
        if not args.name:
            parser.error("--name est requis quand --email est fourni")
        cmd_create(args)


if __name__ == "__main__":
    main()
