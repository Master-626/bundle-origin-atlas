import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.zip.*;

/**
 * JDK 11+ example oracle. Only a fixed set of synthetic property files is read.
 * No input archive is on the class path. Two loaders isolate the two JDK caches.
 */
class BundleOracle {
    static final String BASE="com.quayside.Messages";
    static final String[] KEYS={"departure","same.caption","local.banner","fare:zone","anchor","help","retired.help"};
    static Locale locale(String value) {
        return value.equals("root") ? Locale.ROOT : Locale.forLanguageTag(value);
    }
    static String name(Locale l){return l.equals(Locale.ROOT)?"root":l.toLanguageTag();}
    static String enc(String text) {
        return text==null ? "-" : Base64.getEncoder().encodeToString(text.getBytes(StandardCharsets.UTF_8));
    }
    static class Markers extends ResourceBundle {
        final Map<String,String> marks=new HashMap<>();
        Markers(PropertyResourceBundle p, String origin){for(String k:p.keySet())marks.put(k,origin);}
        public Enumeration<String> getKeys(){return Collections.enumeration(marks.keySet());}
        protected Object handleGetObject(String key){return marks.get(key);}
    }
    static ResourceBundle lookup(Map<String,byte[]> data, Locale requested, boolean markers) {
        ResourceBundle.Control control=new ResourceBundle.Control(){
            public List<String> getFormats(String name){return FORMAT_PROPERTIES;}
            public ResourceBundle newBundle(String base, Locale loc, String format, ClassLoader loader,boolean reload)
                    throws IOException {
                String path=toResourceName(toBundleName(base,loc),"properties");
                byte[] raw=data.get(path); if(raw==null)return null;
                PropertyResourceBundle props=new PropertyResourceBundle(new ByteArrayInputStream(raw));
                return markers ? new Markers(props,name(loc)) : props;
            }
        };
        // No URL or project classpath is ever attached to this loader.
        ClassLoader empty=new ClassLoader(null){};
        try{return ResourceBundle.getBundle(BASE,requested,empty,control);}
        finally{ResourceBundle.clearCache(empty);}
    }
    public static void main(String[] args) throws Exception {
        Map<String,byte[]> data=new HashMap<>();
        try(ZipFile jar=new ZipFile(args[0])){
            for(String suffix:new String[]{"","_en","_fr","_fr_CA","_zh_CN","_zh_cn"}){
                String path="com/quayside/Messages"+suffix+".properties";
                ZipEntry e=jar.getEntry(path); if(e==null)continue;
                if(e.getSize()<0||e.getSize()>65536)throw new IOException("Unexpected demo resource size");
                try(InputStream s=jar.getInputStream(e)){byte[] b=s.readNBytes(65537);if(b.length>65536)throw new IOException("Too large");data.put(path,b);}
            }
        }
        for(String req:new String[]{"fr-CA","en-US","zh-CN"})for(String host:new String[]{"fr","root"}){
            Locale.setDefault(locale(host));
            ResourceBundle values=lookup(data,locale(req),false), origins=lookup(data,locale(req),true);
            for(String key:KEYS){
                String v=null,o=null;
                try{v=values.getString(key);o=origins.getString(key);}catch(MissingResourceException ignored){}
                System.out.println(String.join("\t",req,host,name(values.getLocale()),enc(key),enc(o),enc(v)));
            }
        }
    }
}
