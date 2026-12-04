export type Pool={url:string;user:string;password:string;password_set?:boolean}
export type PoolConfig={common:Pool|null;overrides:Record<string,{mode:string;pool?:Pool}>;logins:Record<string,{username:string;password:string;password_set?:boolean}>}
export const emptyPool=():Pool=>({url:'',user:'',password:''})
export const poolStatus:Record<string,string>={unchanged_password_unverified:'URL et worker conformes · mot de passe non lisible, aucune modification',unchanged:'Déjà conforme · aucune modification',applied:'Pool appliquée et vérifiée',restart_required:'Enregistrée · redémarrage nécessaire',restarting:'Redémarrage envoyé · vérification après reconnexion nécessaire',unmanaged:'Non géré · aucune modification',unsupported:'Configuration non prise en charge',error:'Erreur'}
