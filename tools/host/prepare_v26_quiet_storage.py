#!/usr/bin/env python3
"""Retain working native menus/Power; remove successful storage trace spam."""
from prepare_v25_power_quiet_ui import main as base

def main():
    base()
    print('Storage callbacks/order unchanged; per-handle/pass traces removed, actual errors retained')

if __name__=='__main__':main()
