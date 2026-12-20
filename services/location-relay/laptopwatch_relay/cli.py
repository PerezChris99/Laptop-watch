"""Owner-only provisioning and relay launcher. Never expose enrollment over HTTP."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from laptopwatch.security import PairingRegistry, unb64url

from .app import RelayStore, create_relay
from .push import FirebaseProvider
from .license_policy import RelayLicensePolicy


def main(argv=None):
    parser=argparse.ArgumentParser(description="LaptopWatch private location relay")
    parser.add_argument("--data-dir", type=Path,
                        default=Path(os.environ.get("LAPTOPWATCH_RELAY_DATA", "/srv/laptopwatch")))
    subs=parser.add_subparsers(dest="command",required=True)
    enroll=subs.add_parser("enroll",help="owner-only local enrollment, never over HTTP")
    enroll.add_argument("--id",required=True)
    enroll.add_argument("--key-b64url",required=True)
    enroll.add_argument("--role",choices=["desktop","owner_phone"],required=True)
    revoke=subs.add_parser("revoke")
    revoke.add_argument("--id",required=True)
    serve=subs.add_parser("serve")
    serve.add_argument("--port",type=int,default=8080)
    args=parser.parse_args(argv)
    raw_location_retention = os.environ.get("LW_RELAY_LOCATION_RETENTION_DAYS", "30").strip()
    try:
        location_retention_days = int(raw_location_retention)
    except ValueError:
        parser.error("LW_RELAY_LOCATION_RETENTION_DAYS must be an integer from 1 to 365")
    if not 1 <= location_retention_days <= 365:
        parser.error("LW_RELAY_LOCATION_RETENTION_DAYS must be an integer from 1 to 365")
    args.data_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
    registry=PairingRegistry(args.data_dir / "devices.sqlite")
    storage=RelayStore(args.data_dir / "location.sqlite", retention_days=location_retention_days)
    try:
        if args.command=="enroll":
            key=unb64url(args.key_b64url,32)
            storage.enroll(registry,args.id,key,args.role)
            print("Device enrolled locally; grant only authorized owner keys")
        elif args.command=="revoke":
            registry.revoke(args.id)
            print("Device revoked")
        elif args.command=="serve":
            if not 1024<=args.port<=65535:
                parser.error("port out of range")
            import uvicorn
            raw_retention = os.environ.get("LW_RELAY_INCIDENT_RETENTION_DAYS", "30").strip()
            try:
                retention_days = int(raw_retention)
            except ValueError:
                parser.error("LW_RELAY_INCIDENT_RETENTION_DAYS must be an integer from 1 to 365")
            if not 1 <= retention_days <= 365:
                parser.error("LW_RELAY_INCIDENT_RETENTION_DAYS must be an integer from 1 to 365")
            # Only the reverse proxy should expose this container to WAN.
            project_id=os.environ.get("LAPTOPWATCH_FIREBASE_PROJECT_ID","").strip()
            provider=FirebaseProvider(project_id) if project_id else None
            required=os.environ.get("LW_RELAY_REQUIRE_LICENSE","0")=="1"
            policy=None
            if required:
                issuer=os.environ.get("LW_LICENSE_ISSUER_PUBLIC_KEY","")
                owner=os.environ.get("LW_RELAY_ACCOUNT_ID","")
                if not issuer or not owner:
                    parser.error("Commercial relay requires approved issuer and account ID")
                try:
                    policy=RelayLicensePolicy(issuer,owner)
                except ValueError:
                    parser.error("Invalid commercial relay license configuration")
            uvicorn.run(create_relay(registry,storage,push_provider=provider,license_policy=policy,
                                     retention_days=retention_days),host="0.0.0.0",
                        port=args.port, access_log=False,proxy_headers=False)
    finally:
        storage.close()
        registry.close()
    return 0


if __name__=="__main__":
    sys.exit(main())
