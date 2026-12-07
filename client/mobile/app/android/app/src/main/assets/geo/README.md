# Geo databases

`geoip.dat` and `geosite.dat` (Loyalsoldier/v2ray-rules-dat) are required for the
geo-split routing rules (`geoip:ru`, `geosite:category-ru`). They are large
binaries and are not committed. Download them before building:

```powershell
curl -L -o android/app/src/main/assets/geo/geoip.dat https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geoip.dat
curl -L -o android/app/src/main/assets/geo/geosite.dat https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geosite.dat
```