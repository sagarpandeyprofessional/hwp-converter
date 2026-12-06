// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "HWPtoPDF",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(name: "HWPtoPDF", path: "Sources/HWPtoPDF"),
        .testTarget(name: "HWPtoPDFTests", dependencies: ["HWPtoPDF"], path: "Tests/HWPtoPDFTests"),
    ]
)
