using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Win32;
class Setup {
    const string Key=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\Shiguang";
    static string menu=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),"拾光.lnk");
    static string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Shiguang","Program");
    static string stage="检查安装位置";
    static bool created, copied, linked, registered;
    static string uninstall;
    static void CleanProgram() {
        if(!Directory.Exists(root)||(File.GetAttributes(root)&FileAttributes.ReparsePoint)!=0)return;
        var owned=new System.Collections.Generic.HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using(var zip=new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("bundle")))
            foreach(var e in zip.Entries) owned.Add(Path.GetFullPath(Path.Combine(root,e.FullName)));
        owned.Add(Path.Combine(root,".shiguang-app"));
        Remove(root,owned);
    }
    static void Extract(string dir) {
        if(Directory.Exists(dir)||File.Exists(dir)) throw new IOException("目标已存在，请选择其他位置或先卸载旧版。");
        Directory.CreateDirectory(dir);
        created=true;
        stage="检查目录写入权限";
        using(var probe=new FileStream(Path.Combine(dir,".write-test"),FileMode.CreateNew,FileAccess.Write,FileShare.None,4096,FileOptions.DeleteOnClose))
            probe.WriteByte(1);
        stage="解压程序文件";
        using(var zip=new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("bundle"))) zip.ExtractToDirectory(dir);
        if(!File.Exists(Path.Combine(dir,"Shiguang.exe")))throw new IOException("安装包缺少主程序。");
        File.WriteAllText(Path.Combine(dir,".shiguang-app"),"1");
    }
    static void Remove(string dir, System.Collections.Generic.HashSet<string> owned) {
        if(!Directory.Exists(dir)) return;
        foreach(var entry in Directory.EnumerateFileSystemEntries(dir)) {
            var attr=File.GetAttributes(entry);
            if((attr & FileAttributes.ReparsePoint)!=0) throw new IOException("安装目录含链接，已停止。");
            if((attr & FileAttributes.Directory)!=0) Remove(entry,owned);
            else if(owned.Contains(entry)) File.Delete(entry);
        }
        if(Directory.GetFileSystemEntries(dir).Length==0)Directory.Delete(dir);
    }
    [STAThread] static void Main(string[] args) {
        bool quiet=args.Length==1 && args[0]=="/install";
        bool check=args.Length==1 && args[0]=="/check";
        try {
            string self=Assembly.GetExecutingAssembly().Location;
            if(check) {
                root=Path.Combine(Environment.CurrentDirectory,"verify-"+Guid.NewGuid().ToString("N"),"Program");
                Extract(root);
                return;
            }
            if(args.Length==1 && args[0]=="/remove") {
                root=Path.Combine(Path.GetDirectoryName(self),"Program");
                stage="卸载程序";
                if(!Path.GetFileName(self).StartsWith("Uninstall-",StringComparison.OrdinalIgnoreCase) ||
                   !File.Exists(Path.Combine(root,".shiguang-app"))) throw new IOException("请使用系统的已安装应用卸载拾光。");
                if(MessageBox.Show("卸载拾光程序？照片、索引和设置将保留。","拾光",MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
                if(Directory.Exists(root) && (File.GetAttributes(root)&FileAttributes.ReparsePoint)!=0)throw new IOException("安装路径异常");
                CleanProgram();
                File.Delete(menu);
                Registry.CurrentUser.DeleteSubKeyTree(Key,false);
                MessageBox.Show("应用已移除。卸载助手可手动删除。","拾光");
                return;
            }
            using(var old=Registry.CurrentUser.OpenSubKey(Key)){
                if(old!=null)throw new IOException("检测到已安装的拾光。请先在 Windows 已安装的应用中卸载旧版，照片库会保留。");
            }
            if(!quiet) {
                var choice=MessageBox.Show("安装到以下位置并创建开始菜单快捷方式？\n"+root+"\n\n是：默认安装　否：选择其他位置　取消：退出","拾光安装",MessageBoxButtons.YesNoCancel);
                if(choice==DialogResult.Cancel)return;
                if(choice==DialogResult.No) {
                    using(var picker=new FolderBrowserDialog()){
                        picker.Description="请选择可写的父目录，将在其中创建 Shiguang\\Program";
                        if(picker.ShowDialog()!=DialogResult.OK)return;
                        root=Path.Combine(picker.SelectedPath,"Shiguang","Program");
                    }
                }
            }
            string exe=Path.Combine(root,"Shiguang.exe");
            uninstall=Path.Combine(Path.GetDirectoryName(root),"Uninstall-"+Guid.NewGuid().ToString("N")+".exe");
            if(File.Exists(uninstall)||File.Exists(menu))throw new IOException("已存在同名卸载程序或快捷方式，已停止以避免覆盖。");
            Extract(root);
            stage="写入卸载程序";
            File.Copy(self,uninstall,false);
            copied=true;
            stage="创建开始菜单快捷方式";
            Directory.CreateDirectory(Path.GetDirectoryName(menu));
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic shortcut=shell.CreateShortcut(menu);
            shortcut.TargetPath=exe;
            shortcut.WorkingDirectory=root;
            shortcut.Save();
            linked=true;
            stage="登记当前用户卸载信息";
            using(var k=Registry.CurrentUser.CreateSubKey(Key)){
                registered=true;
                k.SetValue("DisplayName","拾光 Desktop Preview");
                k.SetValue("DisplayIcon",exe);
                k.SetValue("UninstallString","\""+uninstall+"\" /remove");
            }
            if(!quiet)MessageBox.Show("已安装。请从开始菜单打开拾光。","拾光");
        }catch(Exception e){
            Environment.ExitCode=1;
            string report=stage+"失败\n"+root+"\n"+e.Message+"\n错误码 0x"+e.HResult.ToString("X8");
            try {
                if(registered)Registry.CurrentUser.DeleteSubKeyTree(Key,false);
                if(linked)File.Delete(menu);
                if(copied)File.Delete(uninstall);
                if(created)CleanProgram();
            } catch(Exception cleanup){report+="\n部分文件未能回滚："+cleanup.Message;}
            if(quiet||check) {
                try{File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"Shiguang-"+Guid.NewGuid().ToString("N")+".log"),report+"\n"+e);}catch{}
            } else MessageBox.Show(report,"拾光安装");
        }
    }
}
