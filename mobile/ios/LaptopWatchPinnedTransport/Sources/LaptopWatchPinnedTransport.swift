import Foundation
import Security
import CryptoKit
import React
import UIKit
import UserNotifications

/**
 Owner-paired, strict leaf-DER SHA256 trust. Supports self-signed LAN
 certificates only when a short-lived in-person QR's exact hash matches.
 No fallback to regular URLSession, HTTP, system PKI or redirected hosts.
 */

private enum LaptopWatchEvidenceVault {
  static let magic = Data("LWEV1".utf8)
  static let headerBytes = 17
  static let chunkBytes = 1_048_576
  static let tagBytes = 16
  static let maximumBytes: Int64 = 128 * 1024 * 1024
  static let service = "com.kc.laptopwatch.evidence.aesgcm.v1"
  static let account = "evidence-key-v1"

  static func key() throws -> SymmetricKey {
    let query: [String: Any] = [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: service,
      kSecAttrAccount as String: account,
      kSecReturnData as String: true,
      kSecMatchLimit as String: kSecMatchLimitOne
    ]
    var item: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &item)
    if status == errSecSuccess, let data = item as? Data, data.count == 32 {
      return SymmetricKey(data: data)
    }
    guard status == errSecItemNotFound else {
      throw NSError(domain: "LaptopWatchEvidenceVault", code: Int(status))
    }
    var bytes = [UInt8](repeating: 0, count: 32)
    guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else {
      throw NSError(domain: "LaptopWatchEvidenceVault", code: 1)
    }
    let data = Data(bytes)
    var add = query
    add.removeValue(forKey: kSecReturnData as String)
    add.removeValue(forKey: kSecMatchLimit as String)
    add[kSecValueData as String] = data
    add[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
    let added = SecItemAdd(add as CFDictionary, nil)
    if added == errSecDuplicateItem { return try key() }
    guard added == errSecSuccess else {
      throw NSError(domain: "LaptopWatchEvidenceVault", code: Int(added))
    }
    return SymmetricKey(data: data)
  }

  static func rootDirectory() throws -> URL {
    guard let support = FileManager.default.urls(
      for: .applicationSupportDirectory, in: .userDomainMask
    ).first else { throw NSError(domain: "LaptopWatchPrivateEvidence", code: 1) }
    let directory = support.appendingPathComponent("LaptopWatchEvidence", isDirectory: true)
    try FileManager.default.createDirectory(at: directory,
                                            withIntermediateDirectories: true)
    let directoryValues = try directory.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
    guard directoryValues.isDirectory == true && directoryValues.isSymbolicLink != true else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 43)
    }
    try FileManager.default.setAttributes(
      [.protectionKey: FileProtectionType.complete], ofItemAtPath: directory.path)
    var values = URLResourceValues()
    values.isExcludedFromBackup = true
    var protected = directory
    try protected.setResourceValues(values)
    let rootValues = try directory.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
    guard rootValues.isDirectory == true && rootValues.isSymbolicLink != true else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 2)
    }
    return directory
  }

  static func previewDirectory(root: URL) throws -> URL {
    let directory = root.appendingPathComponent(".decrypted", isDirectory: true)
    try FileManager.default.createDirectory(at: directory,
                                            withIntermediateDirectories: true)
    try FileManager.default.setAttributes(
      [.protectionKey: FileProtectionType.complete], ofItemAtPath: directory.path)
    var values = URLResourceValues()
    values.isExcludedFromBackup = true
    var protected = directory
    try protected.setResourceValues(values)
    let rootValues = try directory.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
    guard rootValues.isDirectory == true && rootValues.isSymbolicLink != true else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 40)
    }
    let cutoff = Date().addingTimeInterval(-3600)
    for item in try FileManager.default.contentsOfDirectory(
      at: directory, includingPropertiesForKeys: [.contentModificationDateKey, .isRegularFileKey, .isSymbolicLinkKey]
    ) {
      let name = item.lastPathComponent
      guard name.range(
        of: "^laptopwatch-(photo|video)-[a-f0-9]{32}-[A-Fa-f0-9-]{36}\\.(jpg|mp4)$",
        options: .regularExpression) != nil else { continue }
      let meta = try item.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .contentModificationDateKey])
      if meta.isRegularFile == true && meta.isSymbolicLink != true &&
          (meta.contentModificationDate ?? .distantFuture) < cutoff {
        try? FileManager.default.removeItem(at: item)
      }
    }
    return directory
  }

  static func idBytes(_ id: String) throws -> Data {
    guard id.range(of: "^[a-f0-9]{32}$", options: .regularExpression) != nil else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 3)
    }
    var data = Data(capacity: 16)
    var index = id.startIndex
    for _ in 0..<16 {
      let next = id.index(index, offsetBy: 2)
      guard let byte = UInt8(id[index..<next], radix: 16) else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 4)
      }
      data.append(byte)
      index = next
    }
    return data
  }

  static func nonce(base: Data, counter: UInt32) throws -> AES.GCM.Nonce {
    guard base.count == 12 else { throw NSError(domain: "LaptopWatchPrivateEvidence", code: 5) }
    var bytes = [UInt8](base)
    var carry = UInt64(counter)
    for index in stride(from: 11, through: 0, by: -1) {
      let sum = Int(bytes[index]) + Int(carry & 0xff)
      bytes[index] = UInt8(sum & 0xff)
      carry = (carry >> 8) + UInt64(sum >> 8)
    }
    guard carry == 0 else { throw NSError(domain: "LaptopWatchPrivateEvidence", code: 6) }
    return try AES.GCM.Nonce(data: Data(bytes))
  }

  static func aad(header: Data, kind: String, id: String,
                  counter: UInt32, final: Bool) throws -> Data {
    guard kind == "photo" || kind == "video" else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 7)
    }
    var value = Data()
    value.append(header)
    value.append(0)
    value.append(Data(kind.utf8))
    value.append(0)
    value.append(try idBytes(id))
    var be = counter.bigEndian
    value.append(Data(bytes: &be, count: MemoryLayout<UInt32>.size))
    value.append(final ? 1 : 0)
    return value
  }

  static func readExact(_ handle: FileHandle, count: Int) throws -> Data {
    guard count >= 0 else { throw NSError(domain: "LaptopWatchPrivateEvidence", code: 8) }
    var data = Data()
    while data.count < count {
      let next = try handle.read(upToCount: count - data.count) ?? Data()
      guard !next.isEmpty else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 9)
      }
      data.append(next)
    }
    return data
  }

  static func readChunk(_ handle: FileHandle) throws -> Data {
    var data = Data()
    while data.count < chunkBytes {
      let next = try handle.read(upToCount: chunkBytes - data.count) ?? Data()
      if next.isEmpty { break }
      data.append(next)
    }
    return data
  }

  static func appendLength(_ length: UInt32, to handle: FileHandle) throws {
    var value = length.bigEndian
    try handle.write(contentsOf: Data(bytes: &value, count: 4))
  }

  static func encryptFile(source: URL, target: URL, kind: String, id: String,
                          maxBytes: Int64 = maximumBytes) throws -> Int64 {
    guard kind == "photo" || kind == "video",
          (try? source.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])).map({
            $0.isRegularFile == true && $0.isSymbolicLink != true
          }) == true,
          !FileManager.default.fileExists(atPath: target.path) else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 10)
    }
    let sourceSize = (try FileManager.default.attributesOfItem(atPath: source.path)[.size] as? NSNumber)?.int64Value ?? 0
    guard sourceSize > 0 && sourceSize <= maxBytes else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 11)
    }
    let directory = target.deletingLastPathComponent()
    let temp = directory.appendingPathComponent(".laptopwatch-vault-\(UUID().uuidString).tmp")
    let key = try key()
    var base = Data(count: 12)
    let randomStatus = base.withUnsafeMutableBytes { bytes in
      SecRandomCopyBytes(kSecRandomDefault, bytes.count, bytes.baseAddress!)
    }
    guard randomStatus == errSecSuccess else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 12)
    }
    let header = magic + base
    var counter: UInt32 = 0
    var total: Int64 = 0
    do {
      guard FileManager.default.createFile(atPath: temp.path, contents: nil,
        attributes: [.protectionKey: FileProtectionType.complete]) else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 13)
      }
      let input = try FileHandle(forReadingFrom: source)
      let output = try FileHandle(forWritingTo: temp)
      defer { try? input.close(); try? output.close() }
      try output.write(contentsOf: header)
      while true {
        let chunk = try readChunk(input)
        if chunk.isEmpty { break }
        total += Int64(chunk.count)
        guard total <= maxBytes && counter < UInt32.max else {
          throw NSError(domain: "LaptopWatchPrivateEvidence", code: 14)
        }
        let n = try nonce(base: base, counter: counter)
        let box = try AES.GCM.seal(
          chunk, using: key, nonce: n,
          authenticating: aad(header: header, kind: kind, id: id, counter: counter, final: false)
        )
        let sealed = box.ciphertext + box.tag
        try appendLength(UInt32(sealed.count), to: output)
        try output.write(contentsOf: sealed)
        counter += 1
      }
      guard total > 0 else { throw NSError(domain: "LaptopWatchPrivateEvidence", code: 15) }
      let final = try AES.GCM.seal(
        Data(), using: key, nonce: nonce(base: base, counter: counter),
        authenticating: aad(header: header, kind: kind, id: id, counter: counter, final: true)
      )
      try appendLength(0, to: output)
      try output.write(contentsOf: final.tag)
      try output.synchronize()
      try input.close()
      try output.close()
      guard !FileManager.default.fileExists(atPath: target.path) else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 16)
      }
      try FileManager.default.moveItem(at: temp, to: target)
      try FileManager.default.setAttributes(
        [.protectionKey: FileProtectionType.complete], ofItemAtPath: target.path)
      var values = URLResourceValues()
      values.isExcludedFromBackup = true
      var protected = target
      try protected.setResourceValues(values)
      return total
    } catch {
      try? FileManager.default.removeItem(at: temp)
      throw error
    }
  }

  static func decryptFile(source: URL, directory: URL, kind: String, id: String,
                          maxBytes: Int64 = maximumBytes) throws -> URL {
    guard kind == "photo" || kind == "video",
          (try? source.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])).map({
            $0.isRegularFile == true && $0.isSymbolicLink != true
          }) == true else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 17)
    }
    let sourceSize = (try FileManager.default.attributesOfItem(atPath: source.path)[.size] as? NSNumber)?.int64Value ?? 0
    guard sourceSize >= Int64(headerBytes + 4 + tagBytes) &&
          sourceSize <= maxBytes + maxBytes / Int64(chunkBytes) * 20 + 8192 else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 18)
    }
    try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    try FileManager.default.setAttributes(
      [.protectionKey: FileProtectionType.complete], ofItemAtPath: directory.path)
    let suffix = kind == "photo" ? ".jpg" : ".mp4"
    let target = directory.appendingPathComponent("laptopwatch-\(kind)-\(id)-\(UUID().uuidString).\(suffix)")
    guard FileManager.default.createFile(atPath: target.path, contents: nil,
      attributes: [.protectionKey: FileProtectionType.complete]) else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 19)
    }
    let key = try key()
    var total: Int64 = 0
    var counter: UInt32 = 0
    var shortChunkSeen = false
    do {
      let input = try FileHandle(forReadingFrom: source)
      let output = try FileHandle(forWritingTo: target)
      defer { try? input.close(); try? output.close() }
      let header = try readExact(input, count: headerBytes)
      guard header.prefix(5) == magic else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 20)
      }
      let base = Data(header.suffix(12))
      while true {
        let lengthData = try readExact(input, count: 4)
        let length = lengthData.reduce(UInt32(0)) { ($0 << 8) | UInt32($1) }
        if length == 0 {
          let tag = try readExact(input, count: tagBytes)
          let box = try AES.GCM.SealedBox(
            nonce: nonce(base: base, counter: counter),
            ciphertext: Data(), tag: tag
          )
          let clear = try AES.GCM.open(
            box, using: key,
            authenticating: aad(header: header, kind: kind, id: id, counter: counter, final: true)
          )
          guard clear.isEmpty, (try input.read(upToCount: 1) ?? Data()).isEmpty else {
            throw NSError(domain: "LaptopWatchPrivateEvidence", code: 21)
          }
          break
        }
        guard !shortChunkSeen && length > UInt32(tagBytes) &&
              length <= UInt32(chunkBytes + tagBytes) else {
          throw NSError(domain: "LaptopWatchPrivateEvidence", code: 22)
        }
        let sealed = try readExact(input, count: Int(length))
        let box = try AES.GCM.SealedBox(
          nonce: nonce(base: base, counter: counter),
          ciphertext: Data(sealed.dropLast(tagBytes)),
          tag: Data(sealed.suffix(tagBytes))
        )
        let plaintext = try AES.GCM.open(
          box, using: key,
          authenticating: aad(header: header, kind: kind, id: id, counter: counter, final: false)
        )
        guard !plaintext.isEmpty && plaintext.count <= chunkBytes else {
          throw NSError(domain: "LaptopWatchPrivateEvidence", code: 23)
        }
        total += Int64(plaintext.count)
        guard total <= maxBytes && counter < UInt32.max else {
          throw NSError(domain: "LaptopWatchPrivateEvidence", code: 24)
        }
        try output.write(contentsOf: plaintext)
        shortChunkSeen = plaintext.count < chunkBytes
        counter += 1
      }
      guard total > 0 else { throw NSError(domain: "LaptopWatchPrivateEvidence", code: 25) }
      try output.synchronize()
      try input.close()
      try output.close()
      return target
    } catch {
      try? FileManager.default.removeItem(at: target)
      throw error
    }
  }

  static func vaultURL(kind: String, id: String) throws -> URL {
    guard (kind == "photo" || kind == "video") else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 26)
    }
    _ = try idBytes(id)
    return try rootDirectory().appendingPathComponent(
      "\(kind)-\(id).\(kind == "photo" ? "jpg" : "mp4").lwenc"
    )
  }

  static func hash(_ url: URL) throws -> Data {
    var digest = SHA256()
    let handle = try FileHandle(forReadingFrom: url)
    defer { try? handle.close() }
    while true {
      let part = try handle.read(upToCount: 1_048_576) ?? Data()
      if part.isEmpty { break }
      digest.update(data: part)
    }
    return Data(digest.finalize())
  }

  static func migrateLegacy() throws {
    let directory = try rootDirectory()
    let pattern = try NSRegularExpression(pattern: "^(photo|video)-([a-f0-9]{32})\\.(jpg|mp4)$")
    let entries = try FileManager.default.contentsOfDirectory(
      at: directory, includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey]
    )
    let previews = try previewDirectory(root: directory)
    for raw in entries {
      let name = raw.lastPathComponent
      let range = NSRange(name.startIndex..<name.endIndex, in: name)
      guard let match = pattern.firstMatch(in: name, range: range),
            let kindRange = Range(match.range(at: 1), in: name),
            let idRange = Range(match.range(at: 2), in: name),
            let extRange = Range(match.range(at: 3), in: name) else { continue }
      let kind = String(name[kindRange])
      let id = String(name[idRange])
      let ext = String(name[extRange])
      guard (kind == "photo" && ext == "jpg") || (kind == "video" && ext == "mp4"),
            (try raw.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])).isRegularFile == true,
            (try raw.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])).isSymbolicLink != true else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 27)
      }
      let size = (try FileManager.default.attributesOfItem(atPath: raw.path)[.size] as? NSNumber)?.int64Value ?? 0
      let max = kind == "photo" ? Int64(16 * 1024 * 1024) : maximumBytes
      guard size > 0 && size <= max else { throw NSError(domain: "LaptopWatchPrivateEvidence", code: 28) }
      let target = try vaultURL(kind: kind, id: id)
      if !FileManager.default.fileExists(atPath: target.path) {
        _ = try encryptFile(source: raw, target: target, kind: kind, id: id, maxBytes: max)
      }
      let verify = try decryptFile(source: target, directory: previews, kind: kind, id: id, maxBytes: max)
      do {
        let identical = try hash(raw) == hash(verify)
        try FileManager.default.removeItem(at: verify)
        guard identical else {
          throw NSError(domain: "LaptopWatchPrivateEvidence", code: 29)
        }
      } catch {
        try? FileManager.default.removeItem(at: verify)
        throw error
      }
      try FileManager.default.removeItem(at: raw)
    }
  }

  /** Remove only native-owned interrupted download staging files. */
  static func reapPendingDownloads(root: URL, force: Bool = false) throws {
    let pending = root.appendingPathComponent(".pending", isDirectory: true)
    guard FileManager.default.fileExists(atPath: pending.path) else { return }
    let directoryValues = try pending.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
    guard directoryValues.isDirectory == true && directoryValues.isSymbolicLink != true else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 46)
    }
    let cutoff = Date().addingTimeInterval(-3600)
    for item in try FileManager.default.contentsOfDirectory(
      at: pending, includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey, .contentModificationDateKey]
    ) {
      let allowed = item.lastPathComponent.range(
        of: "^\\.download-[A-Fa-f0-9-]{36}$", options: .regularExpression) != nil
      let values = try item.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .contentModificationDateKey])
      guard allowed && values.isRegularFile == true && values.isSymbolicLink != true else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 47)
      }
      if force || (values.contentModificationDate ?? .distantFuture) < cutoff {
        try FileManager.default.removeItem(at: item)
      }
    }
    if (try FileManager.default.contentsOfDirectory(atPath: pending.path)).isEmpty {
      try FileManager.default.removeItem(at: pending)
    }
  }

  static func prepare() throws -> (URL, URL) {
    let root = try rootDirectory()
    try reapPendingDownloads(root: root)
    try migrateLegacy()
    return (root, try previewDirectory(root: root))
  }

  static func openLocal(kind: String, id: String) throws -> URL {
    let (root, previews) = try prepare()
    let encrypted = try vaultURL(kind: kind, id: id)
    let max = kind == "photo" ? Int64(16 * 1024 * 1024) : maximumBytes
    return try decryptFile(source: encrypted, directory: previews, kind: kind, id: id, maxBytes: max)
  }

  static func closePreview(kind: String, id: String) throws {
    let (root, previews) = try prepare()
    _ = root
    let prefix = "laptopwatch-\(kind)-\(id)-"
    for file in try FileManager.default.contentsOfDirectory(
      at: previews, includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey]
    ) where file.lastPathComponent.hasPrefix(prefix) {
      let attrs = try file.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])
      guard attrs.isRegularFile == true && attrs.isSymbolicLink != true else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 30)
      }
      try FileManager.default.removeItem(at: file)
    }
  }

  static func deleteLocal(kind: String, id: String) throws {
    let url = try vaultURL(kind: kind, id: id)
    let attrs = try url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])
    guard attrs.isRegularFile == true && attrs.isSymbolicLink != true else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 31)
    }
    try FileManager.default.removeItem(at: url)
    try closePreview(kind: kind, id: id)
  }

  static func deleteAll() throws {
    let (root, previews) = try prepare()
    try reapPendingDownloads(root: root, force: true)
    for entry in try FileManager.default.contentsOfDirectory(
      at: root, includingPropertiesForKeys: [.isRegularFileKey, .isDirectoryKey, .isSymbolicLinkKey]
    ) {
      if entry == previews {
        let previewAttrs = try previews.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
        guard previewAttrs.isDirectory == true && previewAttrs.isSymbolicLink != true else {
          throw NSError(domain: "LaptopWatchPrivateEvidence", code: 44)
        }
        for preview in try FileManager.default.contentsOfDirectory(
          at: previews, includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey]
        ) {
          let safeName = preview.lastPathComponent.range(
            of: "^laptopwatch-(photo|video)-[a-f0-9]{32}-[A-Fa-f0-9-]{36}\\.(jpg|mp4)$",
            options: .regularExpression) != nil
          let meta = try preview.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])
          guard safeName && meta.isRegularFile == true && meta.isSymbolicLink != true else {
            throw NSError(domain: "LaptopWatchPrivateEvidence", code: 45)
          }
          try FileManager.default.removeItem(at: preview)
        }
        try FileManager.default.removeItem(at: previews)
        continue
      }
      let name = entry.lastPathComponent
      let allowed = name.range(
        of: "^(photo-[a-f0-9]{32}[.]jpg|video-[a-f0-9]{32}[.]mp4)[.]lwenc$",
        options: .regularExpression) != nil
      let attrs = try entry.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])
      guard allowed && attrs.isRegularFile == true && attrs.isSymbolicLink != true else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 32)
      }
      try FileManager.default.removeItem(at: entry)
    }
    let pending = root.appendingPathComponent(".pending", isDirectory: true)
    if FileManager.default.fileExists(atPath: pending.path) {
      let attrs = try pending.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
      guard attrs.isDirectory == true && attrs.isSymbolicLink != true else {
        throw NSError(domain: "LaptopWatchPrivateEvidence", code: 41)
      }
      for raw in try FileManager.default.contentsOfDirectory(
        at: pending, includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey]
      ) {
        let allowed = raw.lastPathComponent.range(
          of: "^\\.download-[A-Fa-f0-9-]{36}$", options: .regularExpression) != nil
        let meta = try raw.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])
        guard allowed && meta.isRegularFile == true && meta.isSymbolicLink != true else {
          throw NSError(domain: "LaptopWatchPrivateEvidence", code: 42)
        }
        try FileManager.default.removeItem(at: raw)
      }
      try FileManager.default.removeItem(at: pending)
    }
    try FileManager.default.removeItem(at: root)
    let query: [String: Any] = [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: service,
      kSecAttrAccount as String: account
    ]
    let status = SecItemDelete(query as CFDictionary)
    guard status == errSecSuccess || status == errSecItemNotFound else {
      throw NSError(domain: "LaptopWatchEvidenceVault", code: Int(status))
    }
  }
}

@objc(LaptopWatchPinnedTransport)
final class LaptopWatchPinnedTransport: NSObject {
  @objc static func requiresMainQueueSetup() -> Bool { false }

  private class PinDelegate: NSObject, URLSessionDelegate, URLSessionTaskDelegate {
    let host: String
    let expected: Data
    init(host: String, expected: Data) { self.host = host; self.expected = expected }

    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
      guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
            challenge.protectionSpace.host == host,
            let trust = challenge.protectionSpace.serverTrust,
            let certificate = SecTrustGetCertificateAtIndex(trust, 0) else {
        completionHandler(.cancelAuthenticationChallenge, nil)
        return
      }
      let der = SecCertificateCopyData(certificate) as Data
      let actual = Data(SHA256.hash(data: der))
      guard actual.count == expected.count,
            zip(actual, expected).reduce(0, { $0 | Int($1.0 ^ $1.1) }) == 0 else {
        completionHandler(.cancelAuthenticationChallenge, nil)
        return
      }
      // A self-signed certificate is trusted *only* as this verified leaf
      // anchor. Basic X509 checks validity; QR pin binds it to the owner.
      SecTrustSetPolicies(trust, SecPolicyCreateBasicX509())
      guard SecTrustSetAnchorCertificates(trust, [certificate] as CFArray) == errSecSuccess,
            SecTrustSetAnchorCertificatesOnly(trust, true) == errSecSuccess,
            SecTrustEvaluateWithError(trust, nil) else {
        completionHandler(.cancelAuthenticationChallenge, nil)
        return
      }
      completionHandler(.useCredential, URLCredential(trust: trust))
    }

    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
      completionHandler(nil)
    }
  }

  private func privateIP(_ value: String) -> Bool {
    let parts = value.split(separator: ".", omittingEmptySubsequences: false)
    guard parts.count == 4 else { return false }
    let bytes = parts.compactMap { part -> Int? in
      if part.isEmpty || (part.count > 1 && part.first == "0") ||
         part.contains(where: { !$0.isNumber }) { return nil }
      guard let number = Int(part), number >= 0, number <= 255 else { return nil }
      return number
    }
    guard bytes.count == 4 else { return false }
    return bytes[0] == 10 ||
      (bytes[0] == 172 && (16...31).contains(bytes[1])) ||
      (bytes[0] == 192 && bytes[1] == 168)
  }

  private func evidenceURL(_ kind: String, _ id: String) throws -> URL {
    let (root, _) = try LaptopWatchEvidenceVault.prepare()
    let url = try LaptopWatchEvidenceVault.vaultURL(kind: kind, id: id)
    guard url.deletingLastPathComponent() == root else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 33)
    }
    let attrs = try url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])
    guard attrs.isRegularFile == true && attrs.isSymbolicLink != true else {
      throw NSError(domain: "LaptopWatchPrivateEvidence", code: 34)
    }
    return url
  }


  @objc(exportReport:content:resolver:rejecter:)
  func exportReport(_ format: String, content: String,
                    resolver resolve: @escaping RCTPromiseResolveBlock,
                    rejecter reject: @escaping RCTPromiseRejectBlock) {
    guard (format == "csv" || format == "text"),
          content.utf8.count <= 131_072,
          !content.contains("\u{0000}") else {
      reject("REPORT_INVALID", "Incident report exceeds privacy export limits", nil)
      return
    }
    DispatchQueue.main.async {
      guard let scene = UIApplication.shared.connectedScenes.compactMap(
              { $0 as? UIWindowScene }).first(where: { $0.activationState == .foregroundActive }),
            let window = scene.windows.first(where: { $0.isKeyWindow }),
            let controller = window.rootViewController else {
        reject("REPORT_UNAVAILABLE", "No active owner window", nil)
        return
      }
      let directory = FileManager.default.temporaryDirectory
        .appendingPathComponent("LaptopWatch-\(UUID().uuidString)", isDirectory: true)
      do {
        try FileManager.default.createDirectory(at: directory,
                                                withIntermediateDirectories: true)
        let file = directory.appendingPathComponent(
          format == "csv" ? "LaptopWatch-incidents.csv" : "LaptopWatch-incidents.txt")
        try content.write(to: file, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes(
          [.protectionKey: FileProtectionType.complete], ofItemAtPath: file.path)
        let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        if let popover = sheet.popoverPresentationController {
          popover.sourceView = controller.view
          popover.sourceRect = CGRect(x: controller.view.bounds.midX,
                                      y: controller.view.bounds.midY, width: 1, height: 1)
        }
        sheet.completionWithItemsHandler = { _, completed, _, error in
          try? FileManager.default.removeItem(at: directory)
          if completed && error == nil { resolve(true) }
          else { reject("REPORT_EXPORT_CANCELLED", "Owner cancelled report export", nil) }
        }
        controller.present(sheet, animated: true)
      } catch {
        try? FileManager.default.removeItem(at: directory)
        reject("REPORT_EXPORT_FAILED", "Private report export unavailable", nil)
      }
    }
  }

  /** Clear only app-private downloaded evidence on explicit owner unpair. */
  @objc(deleteAllLocal:rejecter:)
  func deleteAllLocal(_ resolve: @escaping RCTPromiseResolveBlock,
                      rejecter reject: @escaping RCTPromiseRejectBlock) {
    do {
      try LaptopWatchEvidenceVault.deleteAll()
      resolve(true)
    } catch {
      reject("EVIDENCE_PURGE_FAILED", "Private evidence was not fully purged", nil)
    }
  }


  @objc(deleteLocal:id:resolver:rejecter:)
  func deleteLocal(_ kind: String, id: String,
                   resolver resolve: @escaping RCTPromiseResolveBlock,
                   rejecter reject: @escaping RCTPromiseRejectBlock) {
    do {
      try LaptopWatchEvidenceVault.deleteLocal(kind: kind, id: id)
      resolve(true)
    } catch {
      reject("EVIDENCE_DELETE_FAILED", "Private evidence deletion denied", nil)
    }
  }


  @objc(exportLocal:id:resolver:rejecter:)
  func exportLocal(_ kind: String, id: String,
                   resolver resolve: @escaping RCTPromiseResolveBlock,
                   rejecter reject: @escaping RCTPromiseRejectBlock) {
    DispatchQueue.main.async {
      do {
        let encrypted = try self.evidenceURL(kind, id)
        let directory = try LaptopWatchEvidenceVault.previewDirectory(
          root: encrypted.deletingLastPathComponent())
        let preview = try LaptopWatchEvidenceVault.decryptFile(
          source: encrypted, directory: directory, kind: kind, id: id,
          maxBytes: kind == "photo" ? 16 * 1024 * 1024 : LaptopWatchEvidenceVault.maximumBytes)
        guard let scene = UIApplication.shared.connectedScenes.compactMap(
                { $0 as? UIWindowScene }).first(where: { $0.activationState == .foregroundActive }),
              let window = scene.windows.first(where: { $0.isKeyWindow }),
              let controller = window.rootViewController else {
          try? FileManager.default.removeItem(at: preview)
          reject("EVIDENCE_EXPORT_UNAVAILABLE", "No active owner interface to share evidence", nil)
          return
        }
        let sheet = UIActivityViewController(activityItems: [preview], applicationActivities: nil)
        if let popover = sheet.popoverPresentationController {
          popover.sourceView = controller.view
          popover.sourceRect = CGRect(x: controller.view.bounds.midX,
                                      y: controller.view.bounds.midY, width: 1, height: 1)
        }
        sheet.completionWithItemsHandler = { _, completed, _, error in
          try? FileManager.default.removeItem(at: preview)
          if completed && error == nil { resolve(true) }
          else { reject("EVIDENCE_EXPORT_CANCELLED", "Owner cancelled evidence export", nil) }
        }
        controller.present(sheet, animated: true)
      } catch {
        reject("EVIDENCE_EXPORT_FAILED", "Private evidence could not be opened", nil)
      }
    }
  }


  /// Public CA-trusted owner relay, separate from self-signed QR-pinned LAN.
  /// No redirects, credentials, alternate ports, arbitrary paths or actions.
  private class RelayDelegate: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
      completionHandler(nil)
    }
  }

  @objc(sendSignedRelay:resolver:rejecter:)
  func sendSignedRelay(_ params: NSDictionary,
                       resolver resolve: @escaping RCTPromiseResolveBlock,
                       rejecter reject: @escaping RCTPromiseRejectBlock) {
    func fail() { reject("RELAY_FAILED", "Owner relay TLS or signed request rejected", nil) }
    guard let raw = params["relayUrl"] as? String,
          raw.count <= 256, let root = URLComponents(string: raw),
          root.scheme == "https", root.user == nil, root.password == nil,
          root.query == nil, root.fragment == nil,
          root.path.isEmpty || root.path == "/",
          root.port == nil || root.port == 443,
          let host = root.host, host.count <= 220,
          host.contains("."), !host.hasSuffix(".invalid"),
          !host.allSatisfy({ $0.isNumber || $0 == "." }),
          host.range(of: "^[A-Za-z0-9][A-Za-z0-9.-]*[A-Za-z0-9]$",
                     options: .regularExpression) != nil,
          let method = params["method"] as? String,
          let path = params["path"] as? String,
          ["GET","POST"].contains(method),
          ["/api/location/latest","/api/incidents/query",
           "/api/push/register","/api/push/unregister",
           "/api/push/status"].contains(path),
          let encoded = params["bodyBase64"] as? String,
          encoded.count <= 6000, let body = Data(base64Encoded: encoded),
          body.count <= 4096,
          method != "GET" || body.isEmpty,
          let headers = params["headers"] as? [String:String],
          let destination = URL(string: "https://\(host)\(path)") else {
      fail()
      return
    }
    let keys = ["X-LaptopWatch-Device","X-LaptopWatch-Nonce",
                "X-LaptopWatch-Timestamp","X-LaptopWatch-Signature"]
    guard keys.allSatisfy({ (headers[$0]?.count ?? 0) > 0 &&
                           (headers[$0]?.count ?? 0) <= 256 }),
          headers.keys.allSatisfy({ keys.contains($0) || $0 == "X-LaptopWatch-License" }),
          (headers["X-LaptopWatch-License"].map { lease in
            lease.count >= 20 && lease.count <= 8192 &&
            lease.utf8.allSatisfy { $0 >= 33 && $0 <= 126 } &&
            lease.filter { $0 == "." }.count == 1
          } ?? true) else {
      fail()
      return
    }
    var request = URLRequest(url: destination, cachePolicy: .reloadIgnoringLocalCacheData,
                             timeoutInterval: 15)
    request.httpMethod = method
    if method == "POST" {
      request.httpBody = body
      request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    }
    for key in keys { request.setValue(headers[key], forHTTPHeaderField: key) }
    if let lease=headers["X-LaptopWatch-License"] {
      request.setValue(lease,forHTTPHeaderField:"X-LaptopWatch-License")
    }
    let config = URLSessionConfiguration.ephemeral
    config.timeoutIntervalForRequest = 15
    config.httpCookieStorage = nil
    config.urlCache = nil
    let session = URLSession(configuration: config, delegate: RelayDelegate(),
                             delegateQueue: nil)
    session.dataTask(with: request) { data, response, error in
      defer { session.invalidateAndCancel() }
      guard error == nil, let response = response as? HTTPURLResponse,
            let data = data, data.count <= 1_048_576,
            response.url?.host == host else { fail(); return }
      resolve(["status": response.statusCode, "bodyBase64": data.base64EncodedString()])
    }.resume()
  }

  /** Native download writes straight to app-private protected disk, never JS. */
  /** Signed evidence is encrypted at rest before it enters the app vault. */
  @objc(downloadPinned:resolver:rejecter:)
  func downloadPinned(_ input: NSDictionary,
                      resolver resolve: @escaping RCTPromiseResolveBlock,
                      rejecter reject: @escaping RCTPromiseRejectBlock) {
    func fail() { reject("EVIDENCE_UNAVAILABLE", "Private signed evidence download failed", nil) }
    guard let host = input["host"] as? String, privateIP(host),
          let port = input["port"] as? Int, (1024...65535).contains(port),
          let pin = input["tlsFingerprint"] as? String,
          pin.count == 64, pin.allSatisfy({ $0.isHexDigit && !$0.isUppercase }),
          let expected = Data(hexString: pin),
          let path = input["path"] as? String, input["method"] as? String == "GET",
          input["bodyBase64"] as? String == "",
          let headers = input["headers"] as? [String: String],
          let url = URL(string: "https://\(host):\(port)\(path)") else {
      fail()
      return
    }
    let pattern = "^/api/evidence/(photo|video)/([a-f0-9]{32})$"
    let regex = try? NSRegularExpression(pattern: pattern)
    let range = NSRange(path.startIndex..<path.endIndex, in: path)
    guard let match = regex?.firstMatch(in: path, range: range),
          match.range == range,
          let kindRange = Range(match.range(at: 1), in: path),
          let idRange = Range(match.range(at: 2), in: path) else {
      fail()
      return
    }
    let kind = String(path[kindRange])
    let evidenceId = String(path[idRange])
    let keys = ["X-LaptopWatch-Device", "X-LaptopWatch-Nonce",
                "X-LaptopWatch-Timestamp", "X-LaptopWatch-Signature"]
    guard keys.allSatisfy({ (headers[$0]?.count ?? 0) > 0 && (headers[$0]?.count ?? 0) <= 256 }),
          headers.keys.allSatisfy({ keys.contains($0) }) else {
      fail()
      return
    }

    // An existing encrypted copy can be reopened offline.
    do {
      let encrypted = try LaptopWatchEvidenceVault.vaultURL(kind: kind, id: evidenceId)
      if FileManager.default.fileExists(atPath: encrypted.path) {
        let preview = try LaptopWatchEvidenceVault.openLocal(kind: kind, id: evidenceId)
        let size = (try FileManager.default.attributesOfItem(atPath: preview.path)[.size] as? NSNumber)?.int64Value ?? 0
        resolve(["uri": preview.absoluteString, "vaultUri": encrypted.absoluteString,
                 "id": evidenceId, "kind": kind, "sizeBytes": size])
        return
      }
    } catch {
      fail()
      return
    }

    var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData,
                             timeoutInterval: 60)
    request.httpMethod = "GET"
    for key in keys { request.setValue(headers[key], forHTTPHeaderField: key) }
    let config = URLSessionConfiguration.ephemeral
    config.httpCookieStorage = nil
    config.urlCache = nil
    config.timeoutIntervalForResource = 60
    let delegate = PinDelegate(host: host, expected: expected)
    let session = URLSession(configuration: config, delegate: delegate, delegateQueue: nil)
    session.downloadTask(with: request) { tempURL, response, error in
      defer { session.invalidateAndCancel() }
      guard error == nil, let response = response as? HTTPURLResponse,
            response.statusCode == 200, let tempURL = tempURL,
            (response.value(forHTTPHeaderField: "Content-Type") ?? "").hasPrefix(
              kind == "photo" ? "image/jpeg" : "video/mp4"
            ) else { fail(); return }
      do {
        let attrs = try FileManager.default.attributesOfItem(atPath: tempURL.path)
        let size = (attrs[.size] as? NSNumber)?.int64Value ?? 0
        let max = kind == "photo" ? Int64(16 * 1024 * 1024) : LaptopWatchEvidenceVault.maximumBytes
        guard size > 0 && size <= max else { fail(); return }
        let (root, _) = try LaptopWatchEvidenceVault.prepare()
        let pending = root.appendingPathComponent(".pending", isDirectory: true)
        try FileManager.default.createDirectory(at: pending, withIntermediateDirectories: true)
        try FileManager.default.setAttributes(
          [.protectionKey: FileProtectionType.complete], ofItemAtPath: pending.path)
        let raw = pending.appendingPathComponent(".download-\(UUID().uuidString)")
        try FileManager.default.moveItem(at: tempURL, to: raw)
        try FileManager.default.setAttributes(
          [.protectionKey: FileProtectionType.complete], ofItemAtPath: raw.path)
        let encrypted = try LaptopWatchEvidenceVault.vaultURL(kind: kind, id: evidenceId)
        do {
          _ = try LaptopWatchEvidenceVault.encryptFile(
            source: raw, target: encrypted, kind: kind, id: evidenceId, maxBytes: max)
        } catch {
          try? FileManager.default.removeItem(at: raw)
          throw error
        }
        try? FileManager.default.removeItem(at: raw)
        try? FileManager.default.removeItem(at: pending)
        let preview = try LaptopWatchEvidenceVault.openLocal(kind: kind, id: evidenceId)
        resolve(["uri": preview.absoluteString, "vaultUri": encrypted.absoluteString,
                 "id": evidenceId, "kind": kind, "sizeBytes": size])
      } catch { fail() }
    }.resume()
  }

  @objc(openLocal:resolver:rejecter:)
  func openLocal(_ input: NSDictionary,
                 resolver resolve: @escaping RCTPromiseResolveBlock,
                 rejecter reject: @escaping RCTPromiseRejectBlock) {
    guard let kind = input["kind"] as? String, let id = input["id"] as? String else {
      reject("EVIDENCE_OPEN_FAILED", "Invalid evidence reference", nil)
      return
    }
    do {
      resolve(try LaptopWatchEvidenceVault.openLocal(kind: kind, id: id).absoluteString)
    } catch {
      reject("EVIDENCE_OPEN_FAILED", "Private encrypted evidence could not be opened", nil)
    }
  }

  @objc(closePreview:id:resolver:rejecter:)
  func closePreview(_ kind: String, id: String,
                    resolver resolve: @escaping RCTPromiseResolveBlock,
                    rejecter reject: @escaping RCTPromiseRejectBlock) {
    do {
      try LaptopWatchEvidenceVault.closePreview(kind: kind, id: id)
      resolve(true)
    } catch {
      reject("EVIDENCE_PREVIEW_CLOSE_FAILED", "Private preview could not be closed", nil)
    }
  }


  @objc(sendPinned:resolver:rejecter:)
  func sendPinned(_ input: NSDictionary,
                  resolver resolve: @escaping RCTPromiseResolveBlock,
                  rejecter reject: @escaping RCTPromiseRejectBlock) {
    func denied() { reject("PINNED_REQUEST_FAILED", "Pinned laptop connection unavailable", nil) }
    guard let host = input["host"] as? String, privateIP(host),
          let port = input["port"] as? Int, (1024...65535).contains(port),
          let pin = input["tlsFingerprint"] as? String,
          pin.count == 64, pin.allSatisfy({ $0.isHexDigit && !$0.isUppercase }),
          let expected = Data(hexString: pin),
          let method = input["method"] as? String,
          let path = input["path"] as? String,
          path.count <= 180, !path.contains("//"), !path.contains(".."),
          (method == "GET" || method == "POST"),
          (path == "/pair/request" && method == "POST") ||
             (path.hasPrefix("/api/") &&
              path.allSatisfy({ $0.isASCII && ($0.isLetter || $0.isNumber || "/_-".contains($0)) })),
          let b64 = input["bodyBase64"] as? String,
          b64.count <= 90_000,
          let body = Data(base64Encoded: b64), body.count <= 65_536,
          method != "GET" || body.count == 0,
          let url = URL(string: "https://\(host):\(port)\(path)") else {
      denied()
      return
    }
    let timeout = min(max(input["timeoutMs"] as? Int ?? 15_000, 1_000), 30_000)
    let limit = min(max(input["maxResponseBytes"] as? Int ?? 1_048_576, 1), 134_217_728)
    var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData,
                             timeoutInterval: TimeInterval(timeout) / 1000)
    request.httpMethod = method
    if method == "POST" {
      request.httpBody = body
      request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    }
    if let headers = input["headers"] as? [String: String] {
      let allowed: Set<String> = ["Content-Type","X-LaptopWatch-Device","X-LaptopWatch-Timestamp",
                                  "X-LaptopWatch-Nonce","X-LaptopWatch-Signature"]
      for (key, value) in headers {
        guard allowed.contains(key), value.count <= 256,
              value.unicodeScalars.allSatisfy({ $0.value >= 32 && $0.value <= 126 }) else {
          denied()
          return
        }
        request.setValue(value, forHTTPHeaderField: key)
      }
    }
    let config = URLSessionConfiguration.ephemeral
    config.requestCachePolicy = .reloadIgnoringLocalCacheData
    config.httpCookieStorage = nil
    config.urlCache = nil
    config.timeoutIntervalForRequest = TimeInterval(timeout) / 1000
    config.httpMaximumConnectionsPerHost = 1
    let delegate = PinDelegate(host: host, expected: expected)
    let session = URLSession(configuration: config, delegate: delegate, delegateQueue: nil)
    session.dataTask(with: request) { data, response, error in
      defer { session.invalidateAndCancel() }
      guard error == nil, let http = response as? HTTPURLResponse,
            let data = data, data.count <= limit else {
        denied()
        return
      }
      resolve([
        "status": http.statusCode,
        "bodyBase64": data.base64EncodedString(),
        "contentType": http.value(forHTTPHeaderField: "Content-Type") ?? ""
      ])
    }.resume()
  }

  /// Notification is triggered only after JS validates an authenticated,
  /// fresh owner-paired incident. No event metadata or personal identifiers
  /// appear on the lock screen. Permission must already be user-approved.
  @objc(notifyVerifiedIncident:resolver:rejecter:)
  func notifyVerifiedIncident(_ incidentId: NSNumber,
                              resolver resolve: @escaping RCTPromiseResolveBlock,
                              rejecter reject: @escaping RCTPromiseRejectBlock) {
    let value = incidentId.int64Value
    guard value > 0 && value <= 9_007_199_254_740_991 else {
      reject("INCIDENT_ALERT_INVALID", "Invalid verified incident cursor", nil)
      return
    }
    let center = UNUserNotificationCenter.current()
    center.getNotificationSettings { settings in
      guard settings.authorizationStatus == .authorized ||
            settings.authorizationStatus == .provisional else {
        resolve(false)
        return
      }
      let content = UNMutableNotificationContent()
      content.title = "LaptopWatch"
      content.body = "A new verified event was reported by your paired laptop."
      content.sound = UNNotificationSound.default
      let notification = UNNotificationRequest(
        identifier: "laptopwatch.verified.\(value)",
        content: content, trigger: nil
      )
      center.add(notification) { error in
        if error == nil {
          resolve(true)
        } else {
          reject("INCIDENT_ALERT_UNAVAILABLE", "iPhone could not post a local event alert", nil)
        }
      }
    }
  }

}

private extension Data {
  init?(hexString: String) {
    guard hexString.count.isMultiple(of: 2) else { return nil }
    var result = Data(capacity: hexString.count / 2)
    var i = hexString.startIndex
    while i < hexString.endIndex {
      let j = hexString.index(i, offsetBy: 2)
      guard let v = UInt8(hexString[i..<j], radix: 16) else { return nil }
      result.append(v)
      i = j
    }
    self = result
  }
}
