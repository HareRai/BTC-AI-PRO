# Keep the original Expo quote module and bounded decoder under R8.
# This preserves exact registration identity and the APK verification guard.
-keep class expo.modules.btcquotecodec.** { *; }
