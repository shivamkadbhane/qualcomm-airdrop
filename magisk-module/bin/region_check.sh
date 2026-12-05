#!/system/bin/sh
# Read-only snapshot of Wi-Fi region/band state. Run once on the stock driver and once
# with the AWDL driver loaded, then diff the two files. Changes nothing.
#   su -c "sh /data/adb/modules/xiaomi15-airdrop/bin/region_check.sh stock"
#   su -c "sh /data/adb/modules/xiaomi15-airdrop/bin/region_check.sh awdl"
#   diff /sdcard/region_stock.txt /sdcard/region_awdl.txt
L="${1:-stock}"
O="/sdcard/region_$L.txt"
{
  echo "== driver"
  grep '^qca_cld3_peach_v2 ' /proc/modules
  echo "== props"
  for p in ro.boot.hwc ro.boot.hwversion ro.boot.hwlevel ro.boot.product.hardware.sku ro.miui.region; do
    echo "$p=$(getprop "$p")"
  done
  echo "== country code"
  cmd wifi get-country-code 2>&1
  echo "== band support"
  dumpsys wifi 2>/dev/null | grep -iE '6ghz|60ghz|is5ghz|is24ghz|band.*support|supportedbands' | sort -u | head -20
  echo "== driver log (Xiaomi region decisions appear only right after the stock driver loads)"
  dmesg 2>/dev/null | grep -iE 'BandCapability|not CN build|support 6ghz|country|regdom' | sed 's/^\[[^]]*\] //' | sort -u | tail -20
} > "$O" 2>&1
echo "saved $O"
