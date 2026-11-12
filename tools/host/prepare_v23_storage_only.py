#!/usr/bin/env python3
"""Replace global driver probing with three explicit UFS storage bindings."""
from prepare_v22_normal_boot import main as base,REPO,ROOT
import shutil

def main():
    base()
    folder=REPO/'Platforms/Samsung/gts9uPkg/Applications/UfsBoot'
    shutil.copy2(ROOT/'firmware/UfsStorageConnect.h',folder/'UfsStorageConnect.h')
    print('Only DiskIoDxe / PartitionDxe / Fat DriverBinding callbacks may probe UFS; no ConnectController')

if __name__=='__main__':main()
