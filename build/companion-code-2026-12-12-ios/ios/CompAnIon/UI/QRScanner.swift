// 맥미니의 터미널에 뜬 QR 을 찍습니다 (companionctl.sh phone-qr). 사진은 저장하지 않고, 글자만 읽습니다.

import AVFoundation
import SwiftUI
import UIKit

struct QRScannerSheet: View {
    var onFound: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var state = "asking"     // asking, ok, denied, unavailable

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            if state == "ok" {
                QRCameraView(onFound: onFound, onFail: { state = "unavailable" }).ignoresSafeArea()
                // 가운데 네모 (네 모서리만)
                Viewfinder().frame(width: 230, height: 230)
            } else if state == "denied" || state == "unavailable" {
                VStack(spacing: 14) {
                    Image(systemName: state == "denied" ? "camera.badge.ellipsis" : "camera")
                        .font(.system(size: 30)).foregroundStyle(Theme.muted)
                    Text(L10n.t(state == "denied" ? "camera_denied" : "camera_unavailable"))
                        .font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.ink).multilineTextAlignment(.center)
                    if state == "denied" {
                        Button(L10n.t("open_settings")) {
                            if let url = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(url) }
                        }
                        .buttonStyle(LineButtonStyle())
                        .frame(width: 220)
                    }
                }
                .padding(30)
            }
            VStack {
                HStack {
                    Text(L10n.t("su_scan_go")).font(Theme.sans(17, .semibold, relativeTo: .headline)).foregroundStyle(.white)
                    Spacer()
                    Button { dismiss() } label: {
                        Image(systemName: "xmark").font(.system(size: 15, weight: .semibold)).foregroundStyle(.white)
                            .frame(width: 36, height: 36).background(Color.black.opacity(0.6))
                    }
                    .accessibilityLabel(L10n.t("close"))
                }
                .padding(18)
                Spacer()
                Text(L10n.t("su_scan_hint")).font(Theme.sans(14, relativeTo: .body)).foregroundStyle(.white)
                    .padding(12).background(Color.black.opacity(0.6))
                    .padding(.bottom, 30)
            }
        }
        .task {
            switch AVCaptureDevice.authorizationStatus(for: .video) {
            case .authorized: state = "ok"
            case .notDetermined: state = await AVCaptureDevice.requestAccess(for: .video) ? "ok" : "denied"
            default: state = "denied"
            }
        }
    }
}

private struct Viewfinder: View {
    var body: some View {
        Canvas { gc, size in
            let l: CGFloat = 28
            var p = Path()
            let corners: [(CGFloat, CGFloat, CGFloat, CGFloat)] = [
                (0, 0, 1, 1), (size.width, 0, -1, 1), (0, size.height, 1, -1), (size.width, size.height, -1, -1),
            ]
            for (x, y, dx, dy) in corners {
                p.move(to: CGPoint(x: x, y: y + dy * l))
                p.addLine(to: CGPoint(x: x, y: y))
                p.addLine(to: CGPoint(x: x + dx * l, y: y))
            }
            gc.stroke(p, with: .color(Theme.exec), lineWidth: 3)
        }
        .accessibilityHidden(true)
    }
}

struct QRCameraView: UIViewControllerRepresentable {
    var onFound: (String) -> Void
    var onFail: () -> Void

    func makeUIViewController(context: Context) -> ScannerController {
        let c = ScannerController()
        c.onFound = onFound
        c.onFail = onFail
        return c
    }

    func updateUIViewController(_ controller: ScannerController, context: Context) {}
}

final class ScannerController: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
    var onFound: ((String) -> Void)?
    var onFail: (() -> Void)?
    private let session = AVCaptureSession()
    private var preview: AVCaptureVideoPreviewLayer?
    private var reported = false

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        guard let device = AVCaptureDevice.default(for: .video),
              let input = try? AVCaptureDeviceInput(device: device),
              session.canAddInput(input) else {
            DispatchQueue.main.async { [weak self] in self?.onFail?() }
            return
        }
        session.addInput(input)
        let output = AVCaptureMetadataOutput()
        guard session.canAddOutput(output) else {
            DispatchQueue.main.async { [weak self] in self?.onFail?() }
            return
        }
        session.addOutput(output)
        output.setMetadataObjectsDelegate(self, queue: .main)
        output.metadataObjectTypes = [.qr]
        let layer = AVCaptureVideoPreviewLayer(session: session)
        layer.videoGravity = .resizeAspectFill
        view.layer.addSublayer(layer)
        preview = layer
        let s = session
        DispatchQueue.global(qos: .userInitiated).async { s.startRunning() }
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        preview?.frame = view.bounds
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        let s = session
        DispatchQueue.global(qos: .userInitiated).async { if s.isRunning { s.stopRunning() } }
    }

    nonisolated func metadataOutput(_ output: AVCaptureMetadataOutput, didOutput metadataObjects: [AVMetadataObject],
                                    from connection: AVCaptureConnection) {
        guard let text = (metadataObjects.first as? AVMetadataMachineReadableCodeObject)?.stringValue else { return }
        Task { @MainActor in self.found(text) }
    }

    private func found(_ text: String) {
        guard !reported else { return }
        reported = true
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        onFound?(text)
    }
}
