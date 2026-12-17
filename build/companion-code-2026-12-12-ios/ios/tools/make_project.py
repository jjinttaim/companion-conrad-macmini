"""CompAnIon.xcodeproj 를 만듭니다 (Xcode 16 이후의 '폴더와 맞춰지는 그룹' 형식, objectVersion 77).

폴더 안의 파일을 하나하나 적지 않으므로, ios/CompAnIon, ios/CompAnIonTests, ios/CompAnIonUITests 에
파일을 더하거나 빼도 이 스크립트를 다시 돌릴 필요가 없습니다. Xcode 에서 열어 고쳐도 됩니다.

사용: python3 ios/tools/make_project.py [--bundle-id 번들.아이디] [--team 팀아이디]
"""
import argparse
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
PROJ = os.path.join(ROOT, "CompAnIon.xcodeproj")

APP = "CompAnIon"
# 앱 묶음(.app)과 홈 화면 이름. "CompAnIon" 은 App Store 에서 다른 앱이 이미 써서 업로드가 거절됨 (오류 90129).
# Swift 모듈 이름은 그대로 CompAnIon (테스트의 @testable import CompAnIon).
APP_PRODUCT = "CompAnIon Home"
TESTS = "CompAnIonTests"
UITESTS = "CompAnIonUITests"
DEPLOY = "17.0"
BUILD = "2"  # CFBundleVersion: App Store 에 올릴 때마다 1 씩 올림


def oid(name: str) -> str:
    """같은 이름에는 늘 같은 24자리 번호 (다시 만들어도 차이가 없게)"""
    return hashlib.sha1(("companion-ios/" + name).encode()).hexdigest()[:24].upper()


def q(v: str) -> str:
    """pbxproj 값: 글자, 숫자, 몇 기호만 있으면 그대로, 아니면 따옴표"""
    safe = all(c.isalnum() or c in "._/$" for c in v) and v != ""
    if safe and not v.startswith("$"):
        return v
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def settings_block(d: dict, indent: str) -> str:
    out = []
    for k in sorted(d):
        v = d[k]
        if isinstance(v, list):
            items = "".join(f"{indent}\t\t{q(x)},\n" for x in v)
            out.append(f"{indent}\t{k} = (\n{items}{indent}\t);\n")
        else:
            out.append(f"{indent}\t{k} = {q(str(v))};\n")
    return "".join(out)


def project(bundle_id: str, team: str) -> str:
    ids = {n: oid(n) for n in [
        "project", "main", "products", "app.product", "tests.product", "uitests.product",
        "app.group", "tests.group", "uitests.group",
        "app.target", "tests.target", "uitests.target",
        "app.sources", "app.frameworks", "app.resources",
        "tests.sources", "tests.frameworks", "tests.resources",
        "uitests.sources", "uitests.frameworks", "uitests.resources",
        "tests.proxy", "uitests.proxy", "tests.dep", "uitests.dep",
        "project.list", "app.list", "tests.list", "uitests.list",
        "project.debug", "project.release", "app.debug", "app.release",
        "tests.debug", "tests.release", "uitests.debug", "uitests.release",
    ]}

    common = {
        "ALWAYS_SEARCH_USER_PATHS": "NO",
        "ASSETCATALOG_COMPILER_GENERATE_SWIFT_ASSET_SYMBOL_EXTENSIONS": "YES",
        "CLANG_ANALYZER_NONNULL": "YES",
        "CLANG_ENABLE_MODULES": "YES",
        "CLANG_ENABLE_OBJC_ARC": "YES",
        "COPY_PHASE_STRIP": "NO",
        "ENABLE_STRICT_OBJC_MSGSEND": "YES",
        "ENABLE_USER_SCRIPT_SANDBOXING": "YES",
        "GCC_C_LANGUAGE_STANDARD": "gnu17",
        "GCC_NO_COMMON_BLOCKS": "YES",
        "IPHONEOS_DEPLOYMENT_TARGET": DEPLOY,
        "LOCALIZATION_PREFERS_STRING_CATALOGS": "NO",
        "MTL_FAST_MATH": "YES",
        "SDKROOT": "iphoneos",
        "SWIFT_VERSION": "5.0",
    }
    project_debug = dict(common, **{
        "DEBUG_INFORMATION_FORMAT": "dwarf",
        "ENABLE_TESTABILITY": "YES",
        "GCC_OPTIMIZATION_LEVEL": "0",
        "GCC_PREPROCESSOR_DEFINITIONS": ["DEBUG=1", "$(inherited)"],
        "ONLY_ACTIVE_ARCH": "YES",
        "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "DEBUG $(inherited)",
        "SWIFT_OPTIMIZATION_LEVEL": "-Onone",
    })
    project_release = dict(common, **{
        "DEBUG_INFORMATION_FORMAT": "dwarf-with-dsym",
        "ENABLE_NS_ASSERTIONS": "NO",
        "SWIFT_COMPILATION_MODE": "wholemodule",
        "VALIDATE_PRODUCT": "YES",
    })
    app = {
        "ASSETCATALOG_COMPILER_APPICON_NAME": "AppIcon",
        "ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME": "AccentColor",
        "CODE_SIGN_STYLE": "Automatic",
        "CURRENT_PROJECT_VERSION": BUILD,
        "DEVELOPMENT_TEAM": team,
        "ENABLE_PREVIEWS": "YES",
        "GENERATE_INFOPLIST_FILE": "YES",
        "INFOPLIST_FILE": "Config/Info.plist",
        "INFOPLIST_KEY_CFBundleDisplayName": APP_PRODUCT,
        "INFOPLIST_KEY_LSApplicationCategoryType": "public.app-category.utilities",
        "INFOPLIST_KEY_UIApplicationSceneManifest_Generation": "YES",
        "INFOPLIST_KEY_UIApplicationSupportsIndirectInputEvents": "YES",
        "INFOPLIST_KEY_UISupportedInterfaceOrientations_iPhone": "UIInterfaceOrientationPortrait",
        "INFOPLIST_KEY_UIUserInterfaceStyle": "Dark",
        "LD_RUNPATH_SEARCH_PATHS": ["$(inherited)", "@executable_path/Frameworks"],
        "MARKETING_VERSION": "1.0",
        "PRODUCT_BUNDLE_IDENTIFIER": bundle_id,
        "PRODUCT_MODULE_NAME": APP,
        "PRODUCT_NAME": APP_PRODUCT,
        "SUPPORTED_PLATFORMS": "iphoneos iphonesimulator",
        "SUPPORTS_MACCATALYST": "NO",
        "SUPPORTS_MAC_DESIGNED_FOR_IPHONE_IPAD": "NO",
        "SUPPORTS_XR_DESIGNED_FOR_IPHONE_IPAD": "NO",
        "SWIFT_EMIT_LOC_STRINGS": "YES",
        "TARGETED_DEVICE_FAMILY": "1",
    }
    tests = {
        "BUNDLE_LOADER": "$(TEST_HOST)",
        "CODE_SIGN_STYLE": "Automatic",
        "CURRENT_PROJECT_VERSION": BUILD,
        "DEVELOPMENT_TEAM": team,
        "GENERATE_INFOPLIST_FILE": "YES",
        "MARKETING_VERSION": "1.0",
        "PRODUCT_BUNDLE_IDENTIFIER": bundle_id + ".tests",
        "PRODUCT_NAME": "$(TARGET_NAME)",
        "SWIFT_EMIT_LOC_STRINGS": "NO",
        "TARGETED_DEVICE_FAMILY": "1",
        "TEST_HOST": f"$(BUILT_PRODUCTS_DIR)/{APP_PRODUCT}.app/$(BUNDLE_EXECUTABLE_FOLDER_PATH)/{APP_PRODUCT}",
    }
    uitests = {
        "CODE_SIGN_STYLE": "Automatic",
        "CURRENT_PROJECT_VERSION": BUILD,
        "DEVELOPMENT_TEAM": team,
        "GENERATE_INFOPLIST_FILE": "YES",
        "MARKETING_VERSION": "1.0",
        "PRODUCT_BUNDLE_IDENTIFIER": bundle_id + ".uitests",
        "PRODUCT_NAME": "$(TARGET_NAME)",
        "SWIFT_EMIT_LOC_STRINGS": "NO",
        "TARGETED_DEVICE_FAMILY": "1",
        "TEST_TARGET_NAME": APP,
    }

    I = ids
    t = "\t"
    s = []
    s.append("// !$*UTF8*$!\n{\n\tarchiveVersion = 1;\n\tclasses = {\n\t};\n\tobjectVersion = 77;\n\tobjects = {\n\n")

    s.append("/* Begin PBXContainerItemProxy section */\n")
    for k in ("tests", "uitests"):
        s.append(f"\t\t{I[k + '.proxy']} /* PBXContainerItemProxy */ = {{\n\t\t\tisa = PBXContainerItemProxy;\n"
                 f"\t\t\tcontainerPortal = {I['project']} /* Project object */;\n\t\t\tproxyType = 1;\n"
                 f"\t\t\tremoteGlobalIDString = {I['app.target']};\n\t\t\tremoteInfo = {APP};\n\t\t}};\n")
    s.append("/* End PBXContainerItemProxy section */\n\n")

    s.append("/* Begin PBXFileReference section */\n")
    for k, name, ftype in (("app", APP_PRODUCT + ".app", "wrapper.application"), ("tests", TESTS + ".xctest", "wrapper.cfbundle"),
                           ("uitests", UITESTS + ".xctest", "wrapper.cfbundle")):
        s.append(f"\t\t{I[k + '.product']} /* {name} */ = {{isa = PBXFileReference; explicitFileType = {ftype}; "
                 f"includeInIndex = 0; path = {q(name)}; sourceTree = BUILT_PRODUCTS_DIR; }};\n")
    s.append("/* End PBXFileReference section */\n\n")

    s.append("/* Begin PBXFileSystemSynchronizedRootGroup section */\n")
    for k, path in (("app", APP), ("tests", TESTS), ("uitests", UITESTS)):
        s.append(f"\t\t{I[k + '.group']} /* {path} */ = {{\n\t\t\tisa = PBXFileSystemSynchronizedRootGroup;\n"
                 f"\t\t\tpath = {path};\n\t\t\tsourceTree = \"<group>\";\n\t\t}};\n")
    s.append("/* End PBXFileSystemSynchronizedRootGroup section */\n\n")

    s.append("/* Begin PBXFrameworksBuildPhase section */\n")
    for k in ("app", "tests", "uitests"):
        s.append(f"\t\t{I[k + '.frameworks']} /* Frameworks */ = {{\n\t\t\tisa = PBXFrameworksBuildPhase;\n"
                 f"\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};\n")
    s.append("/* End PBXFrameworksBuildPhase section */\n\n")

    s.append("/* Begin PBXGroup section */\n")
    s.append(f"\t\t{I['main']} = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n"
             f"\t\t\t\t{I['app.group']} /* {APP} */,\n\t\t\t\t{I['tests.group']} /* {TESTS} */,\n"
             f"\t\t\t\t{I['uitests.group']} /* {UITESTS} */,\n\t\t\t\t{I['products']} /* Products */,\n"
             f"\t\t\t);\n\t\t\tsourceTree = \"<group>\";\n\t\t}};\n")
    s.append(f"\t\t{I['products']} /* Products */ = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n"
             f"\t\t\t\t{I['app.product']} /* {APP_PRODUCT}.app */,\n\t\t\t\t{I['tests.product']} /* {TESTS}.xctest */,\n"
             f"\t\t\t\t{I['uitests.product']} /* {UITESTS}.xctest */,\n\t\t\t);\n\t\t\tname = Products;\n"
             f"\t\t\tsourceTree = \"<group>\";\n\t\t}};\n")
    s.append("/* End PBXGroup section */\n\n")

    s.append("/* Begin PBXNativeTarget section */\n")
    for k, name, ptype, deps in (("app", APP, "com.apple.product-type.application", []),
                                 ("tests", TESTS, "com.apple.product-type.bundle.unit-test", ["tests.dep"]),
                                 ("uitests", UITESTS, "com.apple.product-type.bundle.ui-testing", ["uitests.dep"])):
        dep_lines = "".join(f"\t\t\t\t{I[d]} /* PBXTargetDependency */,\n" for d in deps)
        s.append(f"\t\t{I[k + '.target']} /* {name} */ = {{\n\t\t\tisa = PBXNativeTarget;\n"
                 f"\t\t\tbuildConfigurationList = {I[k + '.list']} /* Build configuration list for PBXNativeTarget \"{name}\" */;\n"
                 f"\t\t\tbuildPhases = (\n\t\t\t\t{I[k + '.sources']} /* Sources */,\n\t\t\t\t{I[k + '.frameworks']} /* Frameworks */,\n"
                 f"\t\t\t\t{I[k + '.resources']} /* Resources */,\n\t\t\t);\n\t\t\tbuildRules = (\n\t\t\t);\n"
                 f"\t\t\tdependencies = (\n{dep_lines}\t\t\t);\n"
                 f"\t\t\tfileSystemSynchronizedGroups = (\n\t\t\t\t{I[k + '.group']} /* {name} */,\n\t\t\t);\n"
                 f"\t\t\tname = {name};\n\t\t\tpackageProductDependencies = (\n\t\t\t);\n\t\t\tproductName = {name};\n"
                 f"\t\t\tproductReference = {I[k + '.product']};\n\t\t\tproductType = {q(ptype)};\n\t\t}};\n")
    s.append("/* End PBXNativeTarget section */\n\n")

    s.append("/* Begin PBXProject section */\n")
    s.append(f"\t\t{I['project']} /* Project object */ = {{\n\t\t\tisa = PBXProject;\n\t\t\tattributes = {{\n"
             f"\t\t\t\tBuildIndependentTargetsInParallel = 1;\n\t\t\t\tLastSwiftUpdateCheck = 2600;\n\t\t\t\tLastUpgradeCheck = 2600;\n"
             f"\t\t\t\tTargetAttributes = {{\n"
             f"\t\t\t\t\t{I['app.target']} = {{\n\t\t\t\t\t\tCreatedOnToolsVersion = 26.0;\n\t\t\t\t\t}};\n"
             f"\t\t\t\t\t{I['tests.target']} = {{\n\t\t\t\t\t\tCreatedOnToolsVersion = 26.0;\n\t\t\t\t\t\tTestTargetID = {I['app.target']};\n\t\t\t\t\t}};\n"
             f"\t\t\t\t\t{I['uitests.target']} = {{\n\t\t\t\t\t\tCreatedOnToolsVersion = 26.0;\n\t\t\t\t\t\tTestTargetID = {I['app.target']};\n\t\t\t\t\t}};\n"
             f"\t\t\t\t}};\n\t\t\t}};\n"
             f"\t\t\tbuildConfigurationList = {I['project.list']} /* Build configuration list for PBXProject \"{APP}\" */;\n"
             f"\t\t\tdevelopmentRegion = en;\n\t\t\thasScannedForEncodings = 0;\n\t\t\tknownRegions = (\n\t\t\t\ten,\n\t\t\t\tBase,\n\t\t\t\tko,\n\t\t\t);\n"
             f"\t\t\tmainGroup = {I['main']};\n\t\t\tminimizedProjectReferenceProxies = 1;\n\t\t\tpreferredProjectObjectVersion = 77;\n"
             f"\t\t\tproductRefGroup = {I['products']} /* Products */;\n\t\t\tprojectDirPath = \"\";\n\t\t\tprojectRoot = \"\";\n"
             f"\t\t\ttargets = (\n\t\t\t\t{I['app.target']} /* {APP} */,\n\t\t\t\t{I['tests.target']} /* {TESTS} */,\n"
             f"\t\t\t\t{I['uitests.target']} /* {UITESTS} */,\n\t\t\t);\n\t\t}};\n")
    s.append("/* End PBXProject section */\n\n")

    for phase, isa in (("resources", "PBXResourcesBuildPhase"), ("sources", "PBXSourcesBuildPhase")):
        s.append(f"/* Begin {isa} section */\n")
        for k in ("app", "tests", "uitests"):
            label = "Resources" if phase == "resources" else "Sources"
            s.append(f"\t\t{I[k + '.' + phase]} /* {label} */ = {{\n\t\t\tisa = {isa};\n\t\t\tbuildActionMask = 2147483647;\n"
                     f"\t\t\tfiles = (\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};\n")
        s.append(f"/* End {isa} section */\n\n")

    s.append("/* Begin PBXTargetDependency section */\n")
    for k in ("tests", "uitests"):
        s.append(f"\t\t{I[k + '.dep']} /* PBXTargetDependency */ = {{\n\t\t\tisa = PBXTargetDependency;\n"
                 f"\t\t\ttarget = {I['app.target']} /* {APP} */;\n\t\t\ttargetProxy = {I[k + '.proxy']} /* PBXContainerItemProxy */;\n\t\t}};\n")
    s.append("/* End PBXTargetDependency section */\n\n")

    s.append("/* Begin XCBuildConfiguration section */\n")
    for key, name, d in (("project.debug", "Debug", project_debug), ("project.release", "Release", project_release),
                         ("app.debug", "Debug", app), ("app.release", "Release", app),
                         ("tests.debug", "Debug", tests), ("tests.release", "Release", tests),
                         ("uitests.debug", "Debug", uitests), ("uitests.release", "Release", uitests)):
        s.append(f"\t\t{I[key]} /* {name} */ = {{\n\t\t\tisa = XCBuildConfiguration;\n\t\t\tbuildSettings = {{\n"
                 f"{settings_block(d, t * 3)}\t\t\t}};\n\t\t\tname = {name};\n\t\t}};\n")
    s.append("/* End XCBuildConfiguration section */\n\n")

    s.append("/* Begin XCConfigurationList section */\n")
    for k, kind, name in (("project", "PBXProject", APP), ("app", "PBXNativeTarget", APP),
                          ("tests", "PBXNativeTarget", TESTS), ("uitests", "PBXNativeTarget", UITESTS)):
        s.append(f"\t\t{I[k + '.list']} /* Build configuration list for {kind} \"{name}\" */ = {{\n"
                 f"\t\t\tisa = XCConfigurationList;\n\t\t\tbuildConfigurations = (\n"
                 f"\t\t\t\t{I[k + '.debug']} /* Debug */,\n\t\t\t\t{I[k + '.release']} /* Release */,\n\t\t\t);\n"
                 f"\t\t\tdefaultConfigurationIsVisible = 0;\n\t\t\tdefaultConfigurationName = Release;\n\t\t}};\n")
    s.append("/* End XCConfigurationList section */\n")

    s.append(f"\t}};\n\trootObject = {I['project']} /* Project object */;\n}}\n")
    return "".join(s), ids


def scheme(ids: dict) -> str:
    def ref(k: str, name: str, product: str) -> str:
        return (f'            <BuildableReference\n               BuildableIdentifier = "primary"\n'
                f'               BlueprintIdentifier = "{ids[k + ".target"]}"\n               BuildableName = "{product}"\n'
                f'               BlueprintName = "{name}"\n               ReferencedContainer = "container:CompAnIon.xcodeproj">\n'
                f'            </BuildableReference>\n')
    app_ref = ref("app", APP, APP_PRODUCT + ".app")
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Scheme
   LastUpgradeVersion = "2600"
   version = "1.7">
   <BuildAction
      parallelizeBuildables = "YES"
      buildImplicitDependencies = "YES">
      <BuildActionEntries>
         <BuildActionEntry
            buildForTesting = "YES"
            buildForRunning = "YES"
            buildForProfiling = "YES"
            buildForArchiving = "YES"
            buildForAnalyzing = "YES">
{app_ref}         </BuildActionEntry>
      </BuildActionEntries>
   </BuildAction>
   <TestAction
      buildConfiguration = "Debug"
      selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB"
      selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB"
      shouldUseLaunchSchemeArgsEnv = "YES"
      shouldAutocreateTestPlan = "YES">
      <Testables>
         <TestableReference
            skipped = "NO"
            parallelizable = "NO">
{ref("tests", TESTS, TESTS + ".xctest")}         </TestableReference>
         <TestableReference
            skipped = "NO"
            parallelizable = "NO">
{ref("uitests", UITESTS, UITESTS + ".xctest")}         </TestableReference>
      </Testables>
   </TestAction>
   <LaunchAction
      buildConfiguration = "Debug"
      selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB"
      selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB"
      launchStyle = "0"
      useCustomWorkingDirectory = "NO"
      ignoresPersistentStateOnLaunch = "NO"
      debugDocumentVersioning = "YES"
      debugServiceExtension = "internal"
      allowLocationSimulation = "YES">
      <BuildableProductRunnable
         runnableDebuggingMode = "0">
{app_ref.replace("            ", "         ", 1)}      </BuildableProductRunnable>
   </LaunchAction>
   <ProfileAction
      buildConfiguration = "Release"
      shouldUseLaunchSchemeArgsEnv = "YES"
      savedToolIdentifier = ""
      useCustomWorkingDirectory = "NO"
      debugDocumentVersioning = "YES">
      <BuildableProductRunnable
         runnableDebuggingMode = "0">
{app_ref}      </BuildableProductRunnable>
   </ProfileAction>
   <AnalyzeAction
      buildConfiguration = "Debug">
   </AnalyzeAction>
   <ArchiveAction
      buildConfiguration = "Release"
      revealArchiveInOrganizer = "YES">
   </ArchiveAction>
</Scheme>
'''


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bundle-id", default="io.github.jjinttaim.companion",
                    help="App Store 에 올릴 번들 아이디 (자기 것으로 바꾸세요)")
    ap.add_argument("--team", default="", help="Apple Developer 팀 아이디 (비워 두면 Xcode 에서 고름)")
    a = ap.parse_args()
    text, ids = project(a.bundle_id, a.team)
    os.makedirs(os.path.join(PROJ, "xcshareddata", "xcschemes"), exist_ok=True)
    with open(os.path.join(PROJ, "project.pbxproj"), "w") as f:
        f.write(text)
    with open(os.path.join(PROJ, "xcshareddata", "xcschemes", APP + ".xcscheme"), "w") as f:
        f.write(scheme(ids))
    print("project:", PROJ)


if __name__ == "__main__":
    main()
