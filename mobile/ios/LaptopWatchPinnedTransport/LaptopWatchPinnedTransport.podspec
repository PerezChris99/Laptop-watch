Pod::Spec.new do |s|
  s.name = 'LaptopWatchPinnedTransport'
  s.version = '0.1.0'
  s.summary = 'Private owner-paired certificate-pinned HTTPS for LaptopWatch'
  s.description = 'Native certificate-pinned transfer and device-protected encrypted evidence storage.'
  s.homepage = 'https://github.com/PerezChris99/Laptop-watch'
  s.authors = { 'LaptopWatch maintainers' => 'security@kweeziperez.com' }
  s.license = { :type => 'Proprietary', :file => '../../LICENSE' }
  s.source = { :git => 'https://github.com/PerezChris99/Laptop-watch.git',
               :tag => s.version.to_s }
  s.platform = :ios, '15.1'
  s.source_files = 'Sources/**/*.{swift,m}'
  s.swift_version = '5.0'
  s.dependency 'React-Core'
  s.frameworks = 'Security', 'Foundation', 'UserNotifications'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
