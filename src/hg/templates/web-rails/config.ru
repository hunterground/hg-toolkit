require "rails"
require "action_controller/railtie"
require "logger"

module Hello
  class Application < Rails::Application
    config.load_defaults 8.1
    config.secret_key_base = "0" * 64
    config.eager_load = false
    config.consider_all_requests_local = true
    config.hosts.clear
    config.logger = Logger.new($stdout)
    config.log_level = :info
    config.public_file_server.enabled = false
  end
end

Hello::Application.initialize!
Hello::Application.routes.draw do
  root to: proc { |_env|
    [200, { "content-type" => "text/plain" }, ["hello\n"]]
  }
end
run Hello::Application
