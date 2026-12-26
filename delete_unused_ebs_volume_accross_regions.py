
import boto3
import os
from datetime import datetime, timezone, timedelta
from botocore.exceptions import ClientError, BotoCoreError


# Configuration
MINUTES_OLD = int(os.getenv("MINUTES_OLD", "5"))
DRY_RUN = os.getenv("DRY_RUN", "true").lower() != "false"


def get_all_regions():
    """Get all AWS regions enabled for the account."""

    ec2 = boto3.client("ec2")

    response = ec2.describe_regions(
        AllRegions=False
    )

    return [
        region["RegionName"]
        for region in response["Regions"]
    ]


def delete_old_unattached_volumes(region):
    """Find and optionally delete old unattached EBS volumes."""

    cutoff = datetime.now(timezone.utc) - timedelta(
        minutes=MINUTES_OLD
    )

    ec2 = boto3.client(
        "ec2",
        region_name=region
    )

    paginator = ec2.get_paginator("describe_volumes")

    total_found = 0
    total_deleted = 0

    print(f"\nScanning region: {region}")
    print(f"Cutoff time: {cutoff}")

    try:
        for page in paginator.paginate(
            Filters=[
                {
                    "Name": "status",
                    "Values": ["available"]
                }
            ]
        ):

            for volume in page["Volumes"]:

                volume_id = volume["VolumeId"]
                create_time = volume["CreateTime"]
                size = volume["Size"]
                volume_type = volume["VolumeType"]

                # Check volume age
                if create_time >= cutoff:
                    continue

                total_found += 1

                print("\n--------------------------------")
                print(f"Volume ID    : {volume_id}")
                print(f"Region       : {region}")
                print(f"Size         : {size} GiB")
                print(f"Volume Type  : {volume_type}")
                print(f"Created      : {create_time}")
                print("--------------------------------")

                # Dry-run mode
                if DRY_RUN:
                    print(
                        f"DRY RUN: Volume {volume_id} "
                        "would be deleted."
                    )
                    continue

                # Delete volume
                try:
                    ec2.delete_volume(
                        VolumeId=volume_id
                    )

                    total_deleted += 1

                    print(
                        f"SUCCESS: Deleted {volume_id}"
                    )

                except ClientError as error:
                    print(
                        f"FAILED: {volume_id}: {error}"
                    )

    except (ClientError, BotoCoreError) as error:
        print(
            f"ERROR scanning region {region}: {error}"
        )

    print(f"\nRegion Summary: {region}")
    print(f"Matching volumes: {total_found}")
    print(f"Deleted volumes : {total_deleted}")

    return total_found, total_deleted


def main():

    print("====================================")
    print(" AWS EBS CLEANUP STARTED")
    print("====================================")

    print(f"Execution Mode : {'DRY RUN' if DRY_RUN else 'DELETE'}")
    print(f"Volume Age     : {MINUTES_OLD} minutes")

    # Verify AWS credentials
    try:
        sts = boto3.client("sts")
        identity = sts.get_caller_identity()

        print("\nAWS Account:", identity["Account"])
        print("IAM Identity:", identity["Arn"])

    except (ClientError, BotoCoreError) as error:
        print(f"AWS authentication failed: {error}")
        raise SystemExit(1)

    # Get enabled regions
    try:
        regions = get_all_regions()

    except (ClientError, BotoCoreError) as error:
        print(f"Unable to retrieve AWS regions: {error}")
        raise SystemExit(1)

    print("\nEnabled AWS Regions:")
    print(regions)

    grand_total_found = 0
    grand_total_deleted = 0

    # Scan every enabled region
    for region in regions:

        found, deleted = delete_old_unattached_volumes(
            region
        )

        grand_total_found += found
        grand_total_deleted += deleted

    print("\n====================================")
    print(" AWS EBS CLEANUP COMPLETED")
    print("====================================")

    print(f"Total Matching Volumes : {grand_total_found}")
    print(f"Total Deleted Volumes  : {grand_total_deleted}")

    if DRY_RUN:
        print("\nDRY RUN completed. No volumes were deleted.")


if __name__ == "__main__":
    main()
