# Use AutoApply on Android

AutoApply 1.0 is a signed Android app for Android 10 and later. Its launcher remembers your private server address and opens the mobile dashboard in an Android browser tab. Your account, résumé, application queue, history and counts live on that server. The worker can continue an application after you close the phone app.

## Install and sign in

1. Start AutoApply on the computer or home server that will hold your workspace. Make its web frontend reachable on a **private HTTPS address** from both devices. If you use Tailscale, connect both devices to your tailnet and use your private HTTPS hostname. The workstation's default loopback address works on the workstation only. [Private deployment instructions](DEPLOYMENT.md#private-access-through-tailscale)
2. On your phone, open the private workspace in a browser, then choose **Settings → Android app → Download Android APK**. You can also transfer the signed file directly to your phone. [AutoApply.apk](web/public/downloads/AutoApply.apk)
3. Open the downloaded file. If Android asks, allow the browser or file manager you used to install this app. You can turn that permission off again after installation.
4. Open **AutoApply**, enter your private HTTPS workspace address, and tap **Open dashboard**. Use **Create an account** once or sign in to your existing account. On your PC, open the same address in a browser and sign in with the same email and password.
5. To change servers, close the dashboard tab or use Android Back until you see **Connect to your workspace**, edit the address and tap **Open dashboard**. To switch accounts within the same server, use **Sign out** in the dashboard.

**Explore demo** creates a fresh sample account each time. A personal account is required to share progress across devices. Both devices need network access to see updated counts. An open dashboard checks for changes about every four seconds and refreshes when you return to it. If the workstation runs the server, it must stay awake. Once AutoApply is deployed on an always-on home server, your PC can be off.

## Package and storage

| Property | Value |
|---|---|
| Package | `app.autoapply.mobile` |
| Version | 1.0 (1) |
| Minimum Android | 10 (API 29) |
| Target SDK | 36 |
| Signing | APK Signature Scheme v3, personal sideload |
| Distributed APK SHA-256 | `91b07c0af74b17b7b2a9e3ca672ff85ade7a1b191e505c2278dc76c601590b9b` |
| Signing certificate SHA-256 | `1b59ebd88ab35a2676d2ef9f743ba5d1095426e6976c9088dbe45333506f92e3` |

The launcher requests no Android permissions and stores only the workspace origin in app-private preferences. The browser manages the HTTPS session, file picker and downloads. The address bar identifies the server receiving your login. The Android app supports browser Custom Tabs and the regular browser fallback. [Android browser tabs](https://developer.chrome.com/docs/android/custom-tabs/overview)

Clearing the launcher or changing phones does not delete account data on the server. Signing out ends the current browser session. Browser downloads such as exported résumés remain on the device until removed.

## Build a personal release on Windows

With JDK 17 or newer on PATH and Python 3.12 or newer, run these commands from the repository root. The first command retrieves official Windows SDK packages into the repository's ignored runtime folder. Use an existing Android SDK by setting `ANDROID_HOME` to its directory with platform 36 and build tools 36.0.0 installed.

```powershell
python android/fetch_sdk.py
python android/build.py
Get-FileHash web/public/downloads/AutoApply.apk -Algorithm SHA256
```

The build runs the address-validation tests, compiles the native activity, aligns the APK and verifies its signature before writing the downloadable file. It prints the package and certificate details. The first build creates a personal signing identity in `.runtime/android-signing`. Back up this directory privately to sign future updates to the same installation. A fresh checkout creates a different signing identity. Keep the same signing key and increment the manifest version code for upgrades. [Android build tools](https://developer.android.com/tools/releases/build-tools) · [APK signature verification](https://developer.android.com/tools/apksigner)

## Check the phone workflow

```powershell
.\.venv\Scripts\python -m pytest tests/test_workflow.py -k phone_approval
.\.venv\Scripts\python -m scripts.ui_check
```

The browser check expects the development stack on port 8787. It signs in independently on phone and PC viewports, approves a simulated submission on the phone and checks that the open PC dashboard automatically shows the same counts and confirmed history. The API regression also checks that logging out on the phone leaves the PC session active.

The optional Windows native smoke test uses a disposable Android 15 emulator, a dedicated adb server and the installed APK. Run `python android/fetch_sdk.py --emulator` to install the emulator, platform-tools and the API 35 AOSP default x86_64 system image in the project SDK. Run `python android/emulator_check.py` to capture the setup screen and check the outgoing HTTPS intent using a reserved synthetic host. This test needs available emulator ports 5584 and 5585 and virtualization support.
