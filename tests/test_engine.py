"""Static release analysis contract, Java lookup semantics and fail-closed limits."""
import hashlib
import io
import unittest
import warnings
import zipfile
from bundle_origin_atlas.engine import AuditError, analyze, validate_contract
from bundle_origin_atlas._properties import candidates, properties
from bundle_origin_atlas.fixtures import CONTRACT, jar


def pack(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for k,v in files:
            z.writestr(k,v.encode() if isinstance(v,str) else v)
    return out.getvalue()


def contract(req=("fr-CA",), host=("de",), keys=("key",)):
    return {"families":[{"base":"p.M","keys":list(keys)}],"requests":list(req),"hosts":list(host)}


def snapshot(files, c=None):
    j = pack(files)
    return analyze(j,j,c or contract())


class Origins(unittest.TestCase):
    def test_demo_counts_case_mismatch_and_stable_identifiers(self):
        old, new = jar("old"),jar("new")
        r = analyze(old,new,CONTRACT)
        self.assertEqual(r["counts"]["lookups"],42)
        self.assertEqual(r["counts"]["origin_only"],3)
        self.assertEqual(r["counts"]["lost"],6)
        self.assertEqual(r["counts"]["changed"],19)
        self.assertEqual(r["warnings"],[{"base":"com.quayside.Messages","side":"new","code":"case_mismatch",
              "path":"com/quayside/Messages_zh_cn.properties","expected":"com/quayside/Messages_zh_CN.properties",
              "locale":"zh-CN"}])
        self.assertEqual(r,analyze(old,new,CONTRACT))
        clean=analyze(old,jar("corrected"),CONTRACT)
        self.assertNotEqual(clean["report_id"],r["report_id"])
        self.assertEqual(clean["counts"]["changed"],0)
        self.assertEqual(clean["scenarios"][0]["id"],r["scenarios"][0]["id"])

    def test_selected_bundle_is_not_the_per_key_origin_and_values_can_be_equal(self):
        old=pack([("p/M.properties","a=root\nb=x"),("p/M_fr.properties","a=un\nb=x"),("p/M_fr_CA.properties","b=x")])
        new=pack([("p/M.properties","a=root\nb=x"),("p/M_fr.properties","a=deux\nb=x"),("p/M_fr_CA.properties","empty=")])
        s=analyze(old,new,contract(keys=["a","b","empty","neither"]))["scenarios"][0]
        self.assertEqual(s["old"]["selected"],"fr-CA")
        self.assertEqual(s["new"]["selected"],"fr-CA")
        self.assertEqual(s["new"]["keys"]["a"]["origin"],"fr")
        self.assertEqual(s["changes"]["a"]["kind"],"value_changed")
        self.assertEqual(s["changes"]["b"]["kind"],"origin_changed")
        self.assertEqual(s["changes"]["empty"]["kind"],"gained")
        self.assertEqual(s["new"]["keys"]["empty"]["value"],"")
        self.assertEqual(s["new"]["keys"]["empty"]["value_sha256"],hashlib.sha256(b"").hexdigest())
        self.assertEqual(s["changes"]["neither"]["kind"],"missing")
        self.assertIsNone(s["new"]["keys"]["neither"]["origin"])

    def test_host_bundle_considered_before_root_but_not_for_missing_key_in_requested_bundle(self):
        c=contract(req=["es","fr","root"],host=["de"],keys=["key","host_only"])
        r=snapshot([("p/M.properties","key=root"),("p/M_de.properties","host_only=nur hier"),
                    ("p/M_fr.properties","else=ailleurs")],c)
        es,fr,root=[s["new"] for s in r["scenarios"]]
        self.assertEqual((es["selection"],es["selected"]),("host","de"))
        self.assertEqual(es["keys"]["key"]["origin"],"root")
        self.assertEqual(es["host_chain"],["de","root"])
        self.assertEqual(fr["keys"]["key"]["origin"],"root")
        self.assertIsNone(fr["keys"]["host_only"]["origin"])
        self.assertEqual(fr["host_chain"],[])
        self.assertEqual(root["selected"],"root")
        self.assertIsNone(root["keys"]["host_only"]["origin"])

    def test_missing_root_can_select_host_but_no_bundles_remains_missing(self):
        s = snapshot([("p/M_de.properties","key=Deutsch")],contract(req=["root"]))["scenarios"][0]
        self.assertEqual(s["new"]["selected"],"de")
        m = snapshot([("thing.txt","no bundle")])["scenarios"][0]
        self.assertEqual(m["new"]["selection"],"missing")
        self.assertEqual(m["new"]["active_chain"],[])

    def test_chinese_candidates_script_only_inferred_and_literal_parent_distinction(self):
        self.assertEqual(candidates("zh-Hans"),["zh-Hans","zh-CN","zh","root"])
        self.assertEqual(candidates("zh-Hant"),["zh-Hant","zh-TW","zh","root"])
        for r in ("CN","SG","HK","MO","TW"):
            s = "Hans" if r in ("CN","SG") else "Hant"
            self.assertEqual(candidates("zh-"+r),[f"zh-{s}-{r}","zh-"+s,"zh-"+r,"zh","root"])
        self.assertEqual(candidates("zh-Hans-TW"),["zh-Hans-TW","zh-Hans","zh-TW","zh","root"])
        f=[("p/M_zh_Hant.properties","key=繁體"),("p/M_zh_TW.properties","other=x")]
        s=snapshot(f,contract(req=["zh-TW"],host=["root"]))["scenarios"][0]["new"]
        self.assertEqual((s["selected"],s["selection"]),("zh-Hant","inferred"))
        self.assertEqual(s["active_chain"],["zh-Hant","zh-TW"])
        t=snapshot([f[1]],contract(req=["zh-Hans-TW"],host=["root"]))["scenarios"][0]["new"]
        self.assertEqual(t["selection"],"parent")

    def test_script_and_three_digit_region_and_multiple_disjoint_families(self):
        self.assertEqual(candidates("sr-Latn-RS"),["sr-Latn-RS","sr-Latn","sr-RS","sr","root"])
        self.assertEqual(candidates("es-419"),["es-419","es","root"])
        c=contract(req=["es-419"],host=["root"]);c["families"].append({"base":"q.N","keys":["key"]})
        r=snapshot([("p/M_es_419.properties", "key=primero"),("q/N_es.properties", "key=segundo")],c)
        self.assertEqual([s["new"]["keys"]["key"]["value"] for s in r["scenarios"]],["primero","segundo"])

    def test_archive_hash_binds_nonresource_changes_resource_hash_binds_spelling(self):
        c=contract(req=["root"])
        old=pack([("p/M.properties","key=hello")]); new=pack([("p/M.properties","key=\\u0068ello"),("readme.txt","2")])
        r=analyze(old,new,c)
        self.assertEqual(r["counts"]["unchanged"],1)
        self.assertNotEqual(r["hashes"]["old"],r["hashes"]["new"])
        self.assertNotEqual(r["inventory"]["old"]["p.M"]["root"]["sha256"],
                            r["inventory"]["new"]["p.M"]["root"]["sha256"])

    def test_unrelated_classes_are_never_loaded_or_inspected_as_bytecode(self):
        r=snapshot([("p/Application.class",b"These bytes are never a runnable class."),("p/M.properties","key=ok")])
        self.assertEqual(r["scenarios"][0]["new"]["keys"]["key"]["value"],"ok")


class PropertyFormat(unittest.TestCase):
    def test_java_delimiters_continuations_comments_and_escapes(self):
        raw=(b' # ignore\\\nkey   :   Hello\\\r\n  world\r\npath\\:to\\ key=two\n'
             b'bang=keep\\\n #literal\n\\!k value\rsep\\=x : x\\q\n'
             b'utf=\\uD83D\\uDE80\nsp=\\ trailing \\t\\r\\n\\f')
        self.assertEqual(properties(raw,"jdk")[0],
                         {"key":"Helloworld","path:to key":"two","bang":"keep#literal",
                          "!k":"value","sep=x":"xq","utf":"🚀","sp":" trailing \t\r\n\f"})

    def test_latin1_fallback_is_whole_file_and_explicit_modes_are_not_guessed(self):
        data=b"a=caf\xe9\nb=\xc3\xa9"
        p,codec=properties(data,"jdk")
        self.assertEqual(codec,"iso-8859-1")
        self.assertEqual(p,{"a":"café","b":"Ã©"})
        self.assertEqual(properties("a=é".encode(),"jdk")[1],"utf-8")
        with self.assertRaises(AuditError):
            properties(data,"utf-8")
        self.assertEqual(properties("a=é".encode(),"iso-8859-1")[0]["a"],"Ã©")

    def test_bom_is_data_not_removed_and_nonjava_line_separator_is_data(self):
        p,_=properties(b"\xef\xbb\xbfx=v"+ "\u2028k=x".encode(),"jdk")
        self.assertEqual(p,{"\ufeffx":"v\u2028k=x"})

    def test_unicode_duplicate_keys_bad_escape_and_isolated_surrogate_fail_closed(self):
        for raw,code in ((b'key=one\nk\\u0065y=two',"duplicate_property"),(b'a=\\uZZZZ',"invalid_property_escape"),
                         (b'a=\\uD800',"unsupported_surrogate")):
            with self.assertRaises(AuditError) as err:properties(raw,"jdk")
            self.assertEqual(err.exception.code,code)

    def test_empty_prefix_and_end_of_physical_line_follow_java_behavior(self):
        for raw,expect in ((b'\\',{"":""}),(b'\\\n',{"":""}),(b'\\\r\n',{}),
                           (b'\\\n #no=message',{}),(b'\\\n=ok',{"":"ok"}),
                           (b'a=1\\\n',{"a":"1"}),(b'a=1\\\n  ',{"a":"1"})):
            self.assertEqual(properties(raw,"jdk")[0],expect)


class Boundaries(unittest.TestCase):
    def blocked(self, raw, code):
        with self.assertRaises(AuditError) as exc:
            analyze(pack([]),raw,contract())
        self.assertEqual(exc.exception.code,code)
        self.assertEqual(exc.exception.to_dict()["side"],"new")

    def test_reject_ambiguous_member_names_and_special_paths(self):
        for name in ("../x","/etc/sample","foo//bar","x/../one","C:/temp"):
            self.blocked(pack([(name,"no")]),"unsafe_member")
        # Windows' ZIP writer normalizes backslash names on output. Put the
        # actual bytes in both name fields for a platform-independent fixture.
        self.blocked(pack([("a/b.txt","no")]).replace(b"a/b.txt",b"a\\b.txt"),"unsafe_member")
        self.blocked(pack([("p/M.properties","a=1"),("p/m.properties","b=2")]),"ambiguous_member")
        self.blocked(pack([("p","leaf"),("p/M.properties","b=2")]),"ambiguous_member")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore",UserWarning)
            self.blocked(pack([("a","1"),("a","2")]),"ambiguous_member")

    def test_reject_link_multi_release_module_provider_external_manifest_and_nested_layout(self):
        link=zipfile.ZipInfo("p/M.properties");link.create_system=3;link.external_attr=0o120777<<16
        for item,code in (((link,"destination"),"unsafe_member"),
             (("META-INF/versions/11/p/M.properties","key=fast"),"multi_release"),
             (("META-INF/MANIFEST.MF","Manifest-Version: 1.0\r\nMulti-Release: tr\r\n ue\r\n"),"multi_release"),
             (("module-info.class",b"not-loaded"),"module_bundle"),
             (("META-INF/services/java.util.spi.ResourceBundleControlProvider","trusted.No"),"provider_bundle"),
             (("META-INF/MANIFEST.MF","Manifest-Version: 1.0\nClass-Path: other.jar\n"),"external_classpath"),
             (("BOOT-INF/classes/p/M.properties","key=other"),"nested_layout")):
            self.blocked(pack([item]),code)

    def test_manifest_unfolds_utf8_bytes_before_decoding(self):
        # A 72-byte physical line can end partway through a UTF-8 character.
        # java.util.jar.Manifest reconstructs the bytes before decoding them.
        for value in (b"a" * 62 + b"\xc3\r\n \xa9",
                      b"a" * 62 + b"\xf0\r\n \x9f\r\n \x9a\x80"):
            with self.subTest(value=value):
                manifest = b"Manifest-Version: 1.0\r\nComment: " + value + b"\r\n\r\n"
                report = snapshot([("META-INF/MANIFEST.MF", manifest),
                                   ("p/M.properties", "key=ok")])
                self.assertEqual(report["scenarios"][0]["new"]["keys"]["key"]["value"], "ok")

    def test_manifest_still_rejects_invalid_utf8_and_orphan_continuations(self):
        for manifest in (b"Manifest-Version: 1.0\r\nComment: caf\xc3\r\n x\r\n\r\n",
                         b"Manifest-Version: 1.0\r\nComment: \xff\r\n\r\n",
                         b" orphan\r\nManifest-Version: 1.0\r\n\r\n"):
            with self.subTest(manifest=manifest):
                self.blocked(pack([("META-INF/MANIFEST.MF", manifest)]), "invalid_manifest")

    def test_manifest_continuations_keep_profile_restrictions_and_section_boundary(self):
        prefix = b"Manifest-Version: 1.0\r\nComment: caf\xc3\r\n \xa9\r\n"
        for attribute, code in ((b"Multi-Release: tr\r\n ue\r\n", "multi_release"),
                                (b"Class-Path: \r\n other.jar\r\n", "external_classpath")):
            with self.subTest(code=code):
                self.blocked(pack([("META-INF/MANIFEST.MF", prefix + attribute + b"\r\n")]), code)
        manifest = prefix + b"\r\nName: p/\r\nMulti-Release: true\r\nClass-Path: other.jar\r\n\r\n"
        report = snapshot([("META-INF/MANIFEST.MF", manifest), ("p/M.properties", "key=ok")])
        self.assertEqual(report["scenarios"][0]["new"]["keys"]["key"]["value"], "ok")

    def test_refuse_class_shadow_both_base_and_localized(self):
        for name in ("p/M.class","p/M_de.class"):
            self.blocked(pack([(name,b"not-loaded"),("p/M.properties","key=ok")]),"class_shadow")

    def test_corrupt_input_expanded_resource_limit_and_no_foreign_values_in_diagnostic(self):
        self.blocked(b"not a zip","invalid_archive")
        self.blocked(pack([("p/M.properties","A"*(1048576+1))]),"resource_limit")
        with self.assertRaises(AuditError) as err:
            analyze(pack([]),pack([("p/M.properties",b"a=PRIVATE\\uZ234")]),contract())
        self.assertNotIn("PRIVATE",str(err.exception.to_dict()))

    def test_contract_rejects_unsupported_locales_overlapping_families_and_unbounded_matrix(self):
        for tag in ("en-US-x-nonstandard","en-us","en_US","no","nb-NO","nn","he","iw","in","id",
                    "ji","yi","und","en-US-POSIX","x",1):
            with self.subTest(tag=tag), self.assertRaises(AuditError):
                validate_contract(contract(req=[tag]))
        c=contract();c["families"] += [{"base":"p.M_de","keys":["test"]}]
        with self.assertRaises(AuditError) as err:validate_contract(c)
        self.assertEqual(err.exception.code,"ambiguous_family")
        c=contract(req=["fr","de","en"],host=["fr","de","en","root","es","it","ja","zh"],keys=[str(i) for i in range(192)])
        with self.assertRaises(AuditError) as err:validate_contract(c)
        self.assertEqual(err.exception.code,"contract_limit")


if __name__=="__main__":
    unittest.main()
