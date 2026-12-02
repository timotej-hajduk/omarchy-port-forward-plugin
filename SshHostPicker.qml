import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Ui

Column {
  id: root

  required property string configPath
  required property string target
  required property color foreground
  required property string fontFamily
  signal edited(string host)

  readonly property var hosts: hostNames.text.split("\n").filter(Boolean)
  property bool manual: false
  readonly property bool showManual: manual || hosts.length === 0
                                     || (target !== "" && !hosts.includes(target))
  spacing: Style.space(4)

  Process {
    running: true
    command: [
      "python3", "-I",
      decodeURIComponent(Qt.resolvedUrl("ssh_hosts.py").toString().replace(/^file:\/\//, "")),
      root.configPath
    ]
    stdout: StdioCollector { id: hostNames; waitForEnd: true }
  }

  SearchableDropdown {
    id: picker
    readonly property string manualOption: "Enter manually…"
    width: parent.width
    visible: root.hosts.length > 0
    foreground: root.foreground
    fontFamily: root.fontFamily
    showLabel: false
    triggerLabel: "Choose an SSH host"
    placeholderText: "Search SSH hosts"
    options: root.hosts.concat([manualOption])
    // The dropdown also writes value when a host is selected.
    Binding on value { value: root.showManual ? picker.manualOption : root.target }
    onChanged: function(host) {
      root.manual = host === manualOption
      if (root.manual) {
        Qt.callLater(function() { customHost.forceActiveFocus(); customHost.selectAll() })
      } else {
        root.edited(host)
      }
    }
  }

  TextField {
    id: customHost
    width: parent.width
    visible: root.showManual
    foreground: root.foreground
    font.family: root.fontFamily
    placeholderText: "user@host"
    text: root.target
    onTextEdited: {
      root.manual = true
      root.edited(text)
    }
  }
}
