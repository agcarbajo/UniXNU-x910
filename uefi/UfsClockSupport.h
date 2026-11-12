// SPDX-License-Identifier: BSD-2-Clause-Patent
// SM8550 branch offsets: Linux drivers/clk/qcom/gcc-sm8550.c and NativeUfs/GccUfs.h.
// Keep ABL's RCG/PLL plan and PHY setup. Do not reset the shared clock tree.
typedef struct {
  CONST CHAR8 *Name;
  UINTN Offset;
} X910_UFS_CLOCK;

STATIC CONST X910_UFS_CLOCK mUfsClocks[] = {
  { "gcc_ufs_phy_axi_clk", 0x77018 },
  { "gcc_ufs_phy_ahb_clk", 0x77024 },
  { "gcc_ufs_phy_tx_symbol_0_clk", 0x77028 },
  { "gcc_ufs_phy_rx_symbol_0_clk", 0x7702c },
  { "gcc_ufs_phy_unipro_core_clk", 0x77068 },
  { "gcc_ufs_phy_ice_core_clk", 0x77074 },
  { "gcc_ufs_phy_phy_aux_clk", 0x770b0 },
  { "gcc_ufs_phy_rx_symbol_1_clk", 0x770cc },
  { "gcc_aggre_ufs_phy_axi_clk", 0x770e4 }
};

STATIC UINTN UfsClockRegister (UINTN Id)
{
  UINTN Index;
  for (Index = 0; Index < ARRAY_SIZE (mUfsClocks); Index++) {
    if (ClockStubNameId (mUfsClocks[Index].Name) == Id) {
      return SM8550_GCC_BASE + mUfsClocks[Index].Offset;
    }
  }
  return 0;
}

STATIC EFI_STATUS UfsClockEnable (UINTN Id)
{
  UINTN Address;
  UINT32 Before, After;
  Address = UfsClockRegister (Id);
  if (Address == 0) { return EFI_NOT_FOUND; }
  // GDSC POWER_ON must already be asserted by ABL; no unqualified power sequence.
  if (((MmioRead32 (SM8550_GCC_BASE + 0x77004) & BIT31) == 0) ||
      ((MmioRead32 (SM8550_GCC_BASE + 0x9e000) & BIT31) == 0)) {
    DEBUG ((DEBUG_ERROR, "X910 UFS: ABL power domain is off; refusing gate write\n"));
    return EFI_NOT_READY;
  }
  Before = MmioRead32 (Address);
  MmioOr32 (Address, BIT0);
  After = MmioRead32 (Address);
  DEBUG ((DEBUG_ERROR, "X910 UFS: gate %lx %08x -> %08x\n", Address, Before, After));
  // CLK_OFF may be set on an idle HWCG branch; test the enable bit only.
  return ((After & BIT0) != 0) ? EFI_SUCCESS : EFI_DEVICE_ERROR;
}

STATIC VOID UfsClockSnapshot (VOID)
{
  UINTN Index;
  UINT32 Gdsc, MemPhy, Ahb;
  DEBUG ((DEBUG_ERROR, "X910 UFS v5: device refclk gate + state-checked link resume\n"));
  Gdsc = MmioRead32 (SM8550_GCC_BASE + 0x77004);
  MemPhy = MmioRead32 (SM8550_GCC_BASE + 0x9e000);
  Ahb = MmioRead32 (SM8550_GCC_BASE + 0x77024);
  DEBUG ((DEBUG_ERROR, "X910 UFS: inherited GDSC=%08x MEMPHY=%08x\n", Gdsc, MemPhy));
  if (((Gdsc & BIT31) != 0) && ((MemPhy & BIT31) != 0) && ((Ahb & BIT0) != 0)) {
    DEBUG ((DEBUG_ERROR, "X910 UFS: HCE=%08x HCS=%08x IS=%08x\n",
            MmioRead32 (0x01d84034), MmioRead32 (0x01d84030), MmioRead32 (0x01d84020)));
  }
  for (Index = 0; Index < ARRAY_SIZE (mUfsClocks); Index++) {
    DEBUG ((DEBUG_ERROR, "X910 UFS: %a=%08x\n", mUfsClocks[Index].Name,
            MmioRead32 (SM8550_GCC_BASE + mUfsClocks[Index].Offset)));
  }
}
